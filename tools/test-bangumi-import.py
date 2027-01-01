"""Offline end-to-end checks for authenticated collection import and resumption."""

from contextlib import redirect_stderr, redirect_stdout
from base64 import b64decode
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import bangumi
import bangumi_entities as entities
from bangumi_auth import ApiError
import bangumi_import as importer
import bangumi_sync as sync


URL = "https://bangumi.tv/book/list/seiran/collect"
COVER = "https://lain.bgm.tv/r/400/pic/cover/l/00/00/111_sample.jpg"
HIDDEN_COVER = "https://lain.bgm.tv/r/400/pic/cover/l/00/00/222_sample.jpg"
HTML = (bangumi.ROOT / "tools/fixtures/bangumi/collection-page.html").read_text()
IMAGE = (bangumi.ROOT / "data/bangumi/thumbnails/56706.jpg").read_bytes()


def api_row(key, *, private=False):
    return {"subject_id": key, "subject_type": 1, "type": 2, "private": private,
            "rate": 0 if key == 222 else 9, "tags": ["含空格的标签", "中文"],
            "comment": f"原始短评 {key}\n第二行 & [b]文本[/b]",
            "updated_at": "2001-02-03T04:05:06+08:00",
            "subject": {"id": key, "type": 1, "name": f"Original {key}", "name_cn": f"作品 {key}",
                        "images": {"common": COVER if key == 111 else "https://lain.bgm.tv/img/no_icon_subject.png"}}}


class FakeApi:
    def __init__(self, rows=None, detail=None):
        self.rows = rows if rows is not None else [api_row(111), api_row(222)]
        self.detail = detail if detail is not None else {"id": 222, "images": {"common": HIDDEN_COVER}}
        self.calls = []

    def get(self, path):
        self.calls.append(path)
        if path == "/v0/me":
            return {"username": "seiran", "email": "do-not-save@example.com"}
        if path == "/v0/subjects/222":
            if isinstance(self.detail, Exception):
                raise self.detail
            return deepcopy(self.detail)
        query = parse_qs(urlsplit(path).query)
        offset, subject_type = int(query["offset"][0]), int(query["subject_type"][0])
        rows = [row for row in self.rows if row["subject_type"] == subject_type]
        return {"total": len(rows), "limit": 50, "offset": offset, "data": deepcopy(rows[offset:offset + 50])}


class FakeFetcher:
    def __init__(self, failures=None, html=HTML):
        self.failures, self.html, self.calls = failures or {}, html, []

    def get(self, url, limit):
        self.calls.append(url)
        if url in self.failures:
            raise self.failures[url]
        if url == URL:
            return self.html.encode()
        if url in {COVER, HIDDEN_COVER}:
            return IMAGE
        raise AssertionError(f"Unexpected URL: {url}")


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="bangumi-import-test-")
        self.root = Path(self.temporary.name)
        self.work, self.data, self.reports = (self.root / name for name in ("work", "data", "reports"))
        self.addCleanup(self.temporary.cleanup)

    def run_import(self, api=None, fetcher=None, fresh=False, types=None, mode="update"):
        with redirect_stdout(StringIO()):
            return importer.synchronize(api or FakeApi(), "seiran", types or ["book"], self.work,
                                        self.data, self.reports, fetcher or FakeFetcher(), fresh,
                                        private_dir=self.root / ".local/bangumi", mode=mode)

    def data_snapshot(self):
        return {str(path.relative_to(self.data)): (path.read_bytes(), path.stat().st_mtime_ns)
                for path in self.data.rglob("*") if path.is_file()}

    def test_cli_uses_environment_token_without_prompting_or_saving_it(self):
        cases = [
            ("new", {"BGM_API_KEY": " primary-token ", "BGM_API_key": "other-token"}, "primary-token"),
            ("update", {"BGM_API_KEY": " ", "BGM_API_key": "alternate-token"}, "alternate-token"),
        ]
        for mode, env, expected in cases:
            with (self.subTest(mode=mode), patch.dict(os.environ, env, clear=True),
                  patch("sys.argv", ["bangumi_import.py", "--mode", mode]),
                  patch.object(bangumi, "ROOT", self.root),
                  patch("getpass.getpass") as prompt,
                  patch.object(importer, "ApiClient", return_value=FakeApi([])) as client,
                  redirect_stdout(StringIO()) as output):
                importer.main()
                prompt.assert_not_called()
                client.assert_called_once_with(expected)
                self.assertNotIn(expected, output.getvalue())
                for path in self.root.rglob("*.json"):
                    self.assertNotIn(expected, path.read_text())

    def test_invalid_environment_token_is_rejected_without_echo(self):
        with (patch.dict(os.environ, {"BGM_API_KEY": "Bearer invalid-secret"}, clear=True),
              patch("sys.argv", ["bangumi_import.py"]), patch.object(importer.ApiClient, "get") as get,
              redirect_stderr(StringIO()) as errors, self.assertRaises(SystemExit) as stopped):
            importer.main()
        self.assertEqual(stopped.exception.code, 1)
        get.assert_not_called()
        self.assertNotIn("invalid-secret", errors.getvalue())

    def test_new_mode_skips_all_existing_json_images_and_web_requests(self):
        self.run_import()
        before = self.data_snapshot()
        api, fetcher = FakeApi(), FakeFetcher()
        api.rows[0]["comment"] = "remote edit must not overwrite old key"
        report = self.run_import(api, fetcher, mode="new")
        self.assertEqual(report["record_count"], 0)
        self.assertEqual(report["skipped_existing_records"], 2)
        self.assertEqual(report["changes"], [])
        self.assertEqual(fetcher.calls, [])
        self.assertNotIn("/v0/subjects/222", api.calls)
        self.assertEqual(self.data_snapshot(), before)

    def test_new_mode_downloads_missing_key_without_overwriting_existing_key(self):
        self.run_import()
        (self.data / "222.json").unlink()
        (self.data / "thumbnails/222.jpg").unlink()
        before = self.data_snapshot()
        api, fetcher = FakeApi(), FakeFetcher()
        api.rows[0]["rate"] = 3
        report = self.run_import(api, fetcher, mode="new")
        self.assertEqual(report["changes"], [{"subject_id": 222, "kind": "added"}])
        self.assertEqual(report["skipped_existing_records"], 1)
        self.assertNotIn(COVER, fetcher.calls)
        self.assertIn(HIDDEN_COVER, fetcher.calls)
        for path, value in before.items():
            self.assertEqual(self.data_snapshot()[path], value)

    def test_reference_only_subject_does_not_hide_a_new_real_collection(self):
        class ReferenceAPI:
            def get(self, path):
                return {"id": 222, "type": 1, "name": "作品资料", "name_cn": "", "summary": "简介", "infobox": [],
                        "images": {"common": HIDDEN_COVER}}
        with redirect_stdout(StringIO()):
            entities.sync_entity(ReferenceAPI(), FakeFetcher(), self.data, "subject", 222, 66789)
        before = self.data_snapshot()
        report = self.run_import(mode="new")
        self.assertEqual(report["added_records"], 2)
        self.assertEqual(report["skipped_existing_records"], 0)
        self.assertEqual(len(bangumi.read_records(self.data)), 2)
        self.assertEqual(len(entities.read_entities(self.data)), 1)
        self.assertEqual(bangumi.read_json(self.data / "222.json")["collection"]["status"], "done")
        for path, value in before.items():
            self.assertEqual(self.data_snapshot()[path], value)

    def test_new_mode_resume_finishes_images_for_keys_created_during_failed_run(self):
        report = self.run_import(fetcher=FakeFetcher({HIDDEN_COVER: RuntimeError("HTTP 502")}), mode="new")
        self.assertFalse(report["media_complete"])
        self.assertTrue((self.data / "222.json").is_file())
        fetcher = FakeFetcher()
        resumed = self.run_import(fetcher=fetcher, mode="new")
        self.assertTrue(resumed["media_complete"])
        self.assertIn(HIDDEN_COVER, fetcher.calls)
        self.assertNotIn(COVER, fetcher.calls)
        before = self.data_snapshot()
        fetcher = FakeFetcher()
        self.assertEqual(self.run_import(fetcher=fetcher, mode="new")["record_count"], 0)
        self.assertEqual(fetcher.calls, [])
        self.assertEqual(self.data_snapshot(), before)

    def test_new_mode_preserves_unrelated_pending_images(self):
        self.run_import(FakeApi(detail=ApiError(404, "不可见")))
        report = self.run_import(mode="new")
        self.assertTrue(report["media_complete"])
        self.assertEqual(report["pending_thumbnails_total"], 1)
        pending = bangumi.read_json(self.reports / "pending-thumbnails.json")
        self.assertEqual(pending["items"][0]["subject_id"], 222)

    def test_fresh_new_resume_keeps_the_original_key_boundary(self):
        self.run_import(fetcher=FakeFetcher({HIDDEN_COVER: RuntimeError("HTTP 502")}), mode="new")
        report = self.run_import(fresh=True, mode="new")
        self.assertTrue(report["media_complete"])
        self.assertTrue((self.data / "thumbnails/222.jpg").is_file())

    def test_new_resume_preserves_metadata_edited_since_interruption(self):
        self.run_import(fetcher=FakeFetcher({HIDDEN_COVER: RuntimeError("HTTP 502")}), mode="new")
        path = self.data / "222.json"
        edited = bangumi.read_json(path)
        edited["collection"]["comment"] = "local edit made after interruption"
        sync.write_json(path, edited)
        report = self.run_import(mode="new")
        self.assertTrue(report["media_complete"])
        self.assertEqual(bangumi.read_json(path)["collection"]["comment"], edited["collection"]["comment"])
        self.assertTrue((self.data / "thumbnails/222.jpg").is_file())

    def test_new_key_on_a_later_webpage_is_not_missed(self):
        self.run_import()
        before = self.data_snapshot()
        page1 = HTML.replace("读过 (2)", "读过 (4)").replace("</body>", '<a class="p" href="?page=2">››</a></body>')
        page2 = HTML.replace("读过 (2)", "读过 (4)").replace("111", "333").replace("222", "444")
        api = FakeApi([api_row(key) for key in [111, 222, 333, 444]])
        for row in api.rows:
            row["subject"]["images"]["common"] = HIDDEN_COVER

        class LaterPageFetcher(FakeFetcher):
            def get(self, url, limit):
                if url == URL + "?page=2":
                    self.calls.append(url)
                    return page2.encode()
                return super().get(url, limit)

        fetcher = LaterPageFetcher(html=page1)
        report = self.run_import(api, fetcher, mode="new")
        self.assertEqual(report["added_records"], 2)
        self.assertIn(URL + "?page=2", fetcher.calls)
        for name, value in before.items():
            self.assertEqual(self.data_snapshot()[name], value)

    def test_update_reports_field_diff_and_does_not_rewrite_unchanged_files(self):
        self.run_import()
        # Whitespace formatting alone is not a content change.
        path = self.data / "222.json"
        path.write_text(json.dumps(bangumi.read_json(path), ensure_ascii=False))
        before = self.data_snapshot()
        api, fetcher = FakeApi(), FakeFetcher(html=HTML.replace("2026-1-9", "2026-12-12"))
        api.rows[0].update(rate=0, tags=[], comment="")
        report = self.run_import(api, fetcher)
        self.assertEqual(report["added_records"], 0)
        self.assertEqual(report["changed_records"], 1)
        self.assertEqual(report["unchanged_records"], 1)
        changed = report["changes"][0]["fields"]
        self.assertEqual(set(changed), {"collection.rating", "collection.tags", "collection.comment", "collection.date", "collection.date_raw"})
        self.assertEqual(changed["collection.rating"], {"before": 9, "after": None})
        self.assertEqual(changed["collection.comment"]["after"], "")
        for name in ["222.json", "thumbnails/111.jpg", "thumbnails/222.jpg"]:
            self.assertEqual(self.data_snapshot()[name], before[name])
        before = self.data_snapshot()
        self.assertEqual(self.run_import(api, fetcher)["changes"], [])
        self.assertEqual(self.data_snapshot(), before)

    def test_update_keeps_local_records_absent_from_remote(self):
        self.run_import()
        orphan = deepcopy(bangumi.read_json(self.data / "111.json"))
        orphan["subject_id"] = 333
        orphan["subject"]["url"] = "https://bangumi.tv/subject/333"
        orphan["source"]["url"] = orphan["source"]["url"].replace("111", "333")
        orphan["subject"]["cover"]["local_path"] = "thumbnails/333.jpg"
        (self.data / "thumbnails/333.jpg").write_bytes(IMAGE)
        sync.write_json(self.data / "333.json", orphan)
        before = self.data_snapshot()
        self.run_import()
        for name in ["333.json", "thumbnails/333.jpg"]:
            self.assertEqual(self.data_snapshot()[name], before[name])

    def test_update_also_adds_new_keys(self):
        self.run_import()
        (self.data / "222.json").unlink()
        (self.data / "thumbnails/222.jpg").unlink()
        report = self.run_import()
        self.assertEqual(report["changes"], [{"subject_id": 222, "kind": "added"}])
        self.assertTrue((self.data / "thumbnails/222.jpg").is_file())

    def test_update_repairs_missing_images_without_changing_metadata(self):
        self.run_import()
        before = bangumi.read_json(self.data / "111.json")
        (self.data / "thumbnails/111.jpg").unlink()
        fetcher = FakeFetcher()
        report = self.run_import(fetcher=fetcher)
        self.assertEqual(report["downloaded_thumbnails"], 1)
        self.assertIn(COVER, fetcher.calls)
        self.assertEqual(bangumi.read_json(self.data / "111.json"), before)

    def test_cover_format_change_cleans_only_the_replaced_subject_image(self):
        self.run_import()
        api = FakeApi()
        api.rows[0]["subject"]["images"]["common"] = HIDDEN_COVER
        gif = b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")

        class NewImageFetcher(FakeFetcher):
            def get(self, url, limit):
                if url == HIDDEN_COVER:
                    self.calls.append(url)
                    return gif
                return super().get(url, limit)

        self.assertTrue(self.run_import(api, NewImageFetcher())["media_complete"])
        self.assertFalse((self.data / "thumbnails/111.jpg").exists())
        self.assertEqual((self.data / "thumbnails/111.gif").read_bytes(), gif)
        self.assertTrue((self.data / "thumbnails/222.jpg").is_file())

    def test_update_failed_cover_replacement_preserves_old_cover_and_retries(self):
        self.run_import()
        old = bangumi.read_json(self.data / "111.json")["subject"]["cover"]
        api = FakeApi()
        api.rows[0]["subject"]["images"]["common"] = HIDDEN_COVER
        report = self.run_import(api, FakeFetcher({HIDDEN_COVER: RuntimeError("HTTP 502")}))
        self.assertFalse(report["media_complete"])
        self.assertEqual(bangumi.read_json(self.data / "111.json")["subject"]["cover"], old)
        pending = bangumi.read_json(self.reports / "pending-thumbnails.json")
        self.assertEqual(pending["items"][0]["source_url"], HIDDEN_COVER)
        self.assertTrue(self.run_import(api)["media_complete"])
        self.assertEqual(bangumi.read_json(self.data / "111.json")["subject"]["cover"]["source_url"], HIDDEN_COVER)

    def test_empty_account_succeeds_without_creating_a_database(self):
        for mode in ["new", "update"]:
            with self.subTest(mode=mode):
                fetcher = FakeFetcher()
                report = self.run_import(FakeApi([]), fetcher, mode=mode)
                self.assertEqual(report["changes"], [])
                self.assertTrue(report["metadata_complete"] and report["media_complete"])
                self.assertEqual(fetcher.calls, [])
        self.assertFalse(list(self.root.rglob("*.sqlite")))
        self.assertFalse(list(self.root.rglob("*.sql")))

    def test_complete_import_preserves_web_date_and_api_text(self):
        report = self.run_import()
        self.assertTrue(report["metadata_complete"] and report["media_complete"])
        records = bangumi.read_records(self.data)
        first, second = records
        self.assertEqual(first["collection"]["date"], "2026-01-09")
        self.assertEqual(first["collection"]["rating"], 9)
        self.assertEqual(first["collection"]["comment"], api_row(111)["comment"])
        self.assertEqual(first["collection"]["tags"], ["含空格的标签", "中文"])
        self.assertEqual(first["source"]["method"], "api_with_collection_html_date")
        self.assertIsNone(second["collection"]["rating"])
        self.assertEqual(second["subject"]["cover"]["source_url"], HIDDEN_COVER)
        self.assertTrue((self.data / "thumbnails/222.jpg").is_file())
        self.assertFalse(list(self.root.rglob("*.part")))
        self.assertNotIn("do-not-save@example.com", "".join(path.read_text() for path in self.root.rglob("*.json")))

    def test_api_empty_category_skips_html_and_keeps_other_categories(self):
        api, fetcher = FakeApi(), FakeFetcher()
        report = self.run_import(api, fetcher, types=["book", "real"])
        self.assertTrue(report["metadata_complete"] and report["media_complete"])
        self.assertEqual(report["record_count"], 2)
        self.assertEqual(report["counts"]["real"], {
            "expected": 0, "collected": 0, "web_skipped": "api_empty_collection", "api_total_including_private": 0,
        })
        self.assertIn(importer.collection_path("seiran", "real", 0), api.calls)
        self.assertFalse(any('/real/list/' in url for url in fetcher.calls))
        self.assertEqual({record['subject_id'] for record in bangumi.read_records(self.data)}, {111, 222})

    def test_nonempty_category_error_is_not_assumed_empty(self):
        row = api_row(333)
        row['subject_type'] = row['subject']['type'] = 6
        api = FakeApi([api_row(111), api_row(222), row])
        real_url = 'https://bangumi.tv/real/list/seiran/collect'
        fetcher = FakeFetcher({real_url: RuntimeError('HTTP 502')})
        with self.assertRaisesRegex(RuntimeError, 'real 第 1 页.*HTTP 502'):
            self.run_import(api, fetcher, types=['book', 'real'])
        self.assertIn(real_url, fetcher.calls)
        self.assertFalse(self.data.exists())

    def test_private_records_never_enter_public_store_or_reports(self):
        private = api_row(333, private=True)
        private["comment"] = "PRIVATE-SENTINEL"
        report = self.run_import(FakeApi([api_row(111), api_row(222), private]))
        self.assertEqual(report["private_records_excluded"], 1)
        self.assertFalse(report["private_backup_complete"])
        self.assertFalse((self.data / "333.json").exists())
        backup = self.root / ".local/bangumi/collections.json"
        self.assertEqual(json.loads(backup.read_text())["records"], [private])
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)
        for directory in (self.data, self.reports):
            for file in directory.rglob("*.json"):
                self.assertNotIn("PRIVATE-SENTINEL", file.read_text())
                self.assertNotIn('"subject_id": 333', file.read_text())

    def test_id_mismatch_blocks_all_formal_writes(self):
        with self.assertRaisesRegex(ValueError, "编号集合不一致"):
            self.run_import(FakeApi([api_row(111), api_row(444)]))
        self.assertFalse(self.data.exists())

    def test_duplicate_or_malformed_api_records_stop_before_formal_writes(self):
        bad = api_row(222)
        del bad["private"]
        for rows in [[api_row(111), api_row(111)], [api_row(111), bad]]:
            with self.subTest(rows=len(rows)), self.assertRaises(ValueError):
                self.run_import(FakeApi(rows), fresh=True)
            self.assertFalse(self.data.exists())

    def test_missing_cover_stays_pending_and_retries_next_run(self):
        report = self.run_import(FakeApi(detail=ApiError(404, "不可见")))
        self.assertTrue(report["metadata_complete"])
        self.assertEqual(report["pending_thumbnails"], 1)
        pending = json.loads((self.reports / "pending-thumbnails.json").read_text())
        self.assertEqual(pending["items"][0]["reason"], "api_cover_unavailable")
        first_mtime = (self.data / "111.json").stat().st_mtime_ns
        api, fetcher = FakeApi(), FakeFetcher()
        resumed = self.run_import(api, fetcher)
        self.assertTrue(resumed["media_complete"])
        self.assertEqual(resumed["reused_thumbnails"], 1)
        self.assertIn("/v0/subjects/222", api.calls)
        self.assertNotIn(COVER, fetcher.calls)
        self.assertEqual(first_mtime, (self.data / "111.json").stat().st_mtime_ns)

    def test_interrupted_images_resume_with_same_metadata_and_cache(self):
        failed = self.run_import(fetcher=FakeFetcher({HIDDEN_COVER: RuntimeError("download interrupted")}))
        self.assertFalse(failed["media_complete"])
        api, fetcher = FakeApi(), FakeFetcher()
        resumed = self.run_import(api, fetcher)
        self.assertTrue(resumed["media_complete"])
        self.assertNotIn("/v0/subjects/222", api.calls)
        self.assertEqual(fetcher.calls.count(URL), 1)
        self.assertNotIn(COVER, fetcher.calls)

    def test_invalidated_token_stops_instead_of_becoming_missing_covers(self):
        with self.assertRaises(ApiError):
            self.run_import(FakeApi(detail=ApiError(401, "过期")))
        self.assertFalse(self.data.exists())

    def test_successful_new_run_refetches_collections_and_preserves_images(self):
        self.run_import()
        api, fetcher = FakeApi(), FakeFetcher()
        api.rows[0]["comment"] = "changed after first import"
        report = self.run_import(api, fetcher)
        self.assertTrue(report["media_complete"])
        self.assertEqual(report["reused_thumbnails"], 2)
        self.assertEqual(json.loads((self.data / "111.json").read_text())["collection"]["comment"], "changed after first import")
        self.assertEqual(fetcher.calls.count(URL), 2)

    def test_fresh_run_removes_old_page_cache_but_preserves_private_backup(self):
        self.run_import(FakeApi(detail=ApiError(404, "不可见")))
        stale = self.work / "api/book-50.json"
        stale.write_text('{"old_page":true}')
        backup = self.root / ".local/bangumi/collections.json"
        backup.parent.mkdir(parents=True)
        backup.write_text('{"old_private_backup":true}')
        self.run_import(fresh=True)
        self.assertFalse(stale.exists())
        self.assertTrue(backup.exists())

    def test_private_backup_survives_project_cache_cleaning(self):
        self.run_import(FakeApi([api_row(111), api_row(222), api_row(333, private=True)]))
        tools = self.root / "tools"
        tools.mkdir()
        shutil.copy2(bangumi.ROOT / "tools/clean.py", tools / "clean.py")
        (self.root / ".work").mkdir()
        (self.root / ".work/temporary.json").write_text('{}')
        subprocess.run([sys.executable, '-B', str(tools / "clean.py")], cwd=self.root, check=True, capture_output=True)
        self.assertFalse((self.root / ".work").exists())
        self.assertTrue((self.root / ".local/bangumi/collections.json").is_file())

    def test_api_pagination_and_global_score_change(self):
        api = FakeApi([api_row(key) for key in range(1, 52)])
        with redirect_stdout(StringIO()):
            records, counts, pages = importer.read_api_collections(api, "seiran", ["book"], self.work, False)
        self.assertEqual(len(records), 51)
        self.assertEqual(counts["book"], {"expected": 51, "collected": 51})
        self.assertEqual(len(pages), 2)
        first = {"total": 1, "data": [api_row(111)]}
        changed = deepcopy(first)
        changed["data"][0]["subject"]["score"] = 9.123
        self.assertEqual(importer.page_signature(first), importer.page_signature(changed))


if __name__ == "__main__":
    unittest.main()
