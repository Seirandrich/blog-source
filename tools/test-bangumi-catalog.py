from contextlib import redirect_stdout
from copy import deepcopy
from io import BytesIO, StringIO
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import bangumi
from bangumi_auth import ApiClient, ApiError
import bangumi_catalog as catalog
from bangumi_catalog_web import complete_catalog


def metadata(total=2):
    return {"id": 86981, "title": "目录试验", "desc": "简介\n第二行", "total": total,
            "created_at": "2025-12-30T15:18:00Z", "updated_at": "2025-12-30T15:36:00Z",
            "creator": {"username": "seiran"}}


class FakeApi:
    def __init__(self, info=None, rows=None):
        self.info = info if info is not None else metadata()
        self.rows = rows if rows is not None else [
            {"id": 56706, "type": 4, "name": "本地作品", "comment": "[b]目录独立评语[/b]\n第二行"},
            {"id": 999999999, "type": 1, "name": "未收藏作品", "comment": "不能丢掉这项"},
        ]

    def get(self, path):
        if path == "/v0/me":
            return {"username": "seiran"}
        if path == "/v0/indices/86981":
            return deepcopy(self.info)
        if path.startswith("/v0/subjects/"):
            raise ApiError(404, "测试作品资料暂不可用")
        offset = int(parse_qs(urlsplit(path).query)["offset"][0])
        return {"total": len(self.rows), "offset": offset, "limit": 50, "data": deepcopy(self.rows[offset:offset + 50])}


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="bangumi-catalog-test-")
        self.root = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)
        (self.root / "data/bangumi/thumbnails").mkdir(parents=True)
        for name in ["56706.json", "thumbnails/56706.jpg"]:
            shutil.copy2(bangumi.ROOT / "data/bangumi" / name, self.root / "data/bangumi" / name)

    def run_import(self, api=None):
        with redirect_stdout(StringIO()):
            return catalog.import_index(api or FakeApi(), 86981, self.root)

    def test_import_preserves_order_comment_date_and_missing_collection(self):
        before = (self.root / "data/bangumi/56706.json").read_bytes()
        self.assertEqual(self.run_import(), "created")
        target = self.root / "content/posts/bangumi-index-86981/index.md"
        text = target.read_text()
        self.assertIn("date: 2025-12-30T23:18:00+08:00", text)
        self.assertIn("draft: true", text)
        self.assertIn('tags: ["杂谈"]', text)
        self.assertIn("[[bangumi:56706]]", text)
        self.assertIn("**目录独立评语**", text)
        self.assertIn("https://bangumi.tv/subject/999999999", text)
        self.assertIn("不能丢掉这项", text)
        self.assertLess(text.index("[[bangumi:56706]]"), text.index("未收藏作品"))
        self.assertEqual((self.root / "data/bangumi/56706.json").read_bytes(), before)
        self.assertFalse((self.root / "data/bangumi/999999999.json").exists())
        self.assertFalse(list(self.root.rglob("*.sqlite")))

    def test_reimport_never_overwrites_local_edits(self):
        self.run_import()
        target = self.root / "content/posts/bangumi-index-86981/index.md"
        before = target.stat().st_mtime_ns
        self.assertEqual(self.run_import(), "unchanged")
        self.assertEqual(target.stat().st_mtime_ns, before)
        target.write_text(target.read_text().replace('tags: ["杂谈"]', 'tags: ["杂谈", "随记"]') + "\n本地补充\n")
        original = target.read_bytes()
        self.assertEqual(self.run_import(), "candidate")
        self.assertEqual(target.read_bytes(), original)
        self.assertTrue((self.root / ".work/bangumi-catalog/86981/index.md").exists())
        self.assertIn("本地补充", (self.root / ".work/bangumi-catalog/86981/changes.diff").read_text())

    def test_subject_outside_collection_is_downloaded_as_reference_and_rendered_as_card(self):
        class SubjectAPI(FakeApi):
            def get(self, path):
                if path == "/v0/subjects/999999999":
                    return {"id": 999999999, "name": "目录外部作品", "name_cn": "本地资料名", "type": 1,
                            "summary": "作品简介", "infobox": [],
                            "images": {"common": "https://lain.bgm.tv/pic/cover/c/test.jpg"}}
                return super().get(path)
        fetcher = Mock()
        fetcher.get.return_value = (self.root / "data/bangumi/thumbnails/56706.jpg").read_bytes()
        before = (self.root / "data/bangumi/56706.json").read_bytes()
        with redirect_stdout(StringIO()):
            status = catalog.import_index(SubjectAPI(), 86981, self.root, fetcher=fetcher)
        self.assertEqual(status, "created")
        article = (self.root / "content/posts/bangumi-index-86981/index.md").read_text()
        self.assertIn("[[bangumi:999999999]]", article)
        self.assertIn("不能丢掉这项", article)
        self.assertNotIn("### [未收藏作品]", article)
        self.assertFalse((self.root / "data/bangumi/999999999.json").exists())
        reference = json.loads((self.root / "data/bangumi/subjects/999999999.json").read_text())
        self.assertEqual(reference["entity_type"], "subject")
        self.assertEqual(reference["subject_type"], "book")
        self.assertEqual(reference["source"]["catalog_ids"], [86981])
        self.assertEqual(reference["cover"]["local_path"], "../thumbnails/subject-999999999.jpg")
        self.assertNotIn("collection", reference)
        self.assertNotIn("不能丢掉这项", json.dumps(reference, ensure_ascii=False))
        self.assertEqual((self.root / "data/bangumi/56706.json").read_bytes(), before)
        target = self.root / "content/posts/bangumi-index-86981/index.md"
        target.write_text(target.read_text() + "\n[[bangumi:character:100656]]\n\n我补写的评语。\n")
        original = target.read_bytes()
        with redirect_stdout(StringIO()):
            self.assertEqual(catalog.import_index(SubjectAPI(), 86981, self.root, fetcher=fetcher), "candidate")
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(len(fetcher.get.call_args_list), 1)

    def test_missing_extra_items_save_an_explicit_partial_draft(self):
        self.assertEqual(self.run_import(FakeApi(info=metadata(total=3))), "created")
        article = (self.root / "content/posts/bangumi-index-86981/index.md").read_text()
        self.assertIn("draft: true", article)
        self.assertIn("本次取得 2/3 项，另有 1 项未取得", article)
        self.assertIn("目录独立评语", article)
        self.assertIn("不能丢掉这项", article)
        report = json.loads((self.root / ".work/bangumi-catalog/86981/diagnostic.json").read_text())
        self.assertEqual(report["metadata_total"], 3)
        self.assertEqual(report["subject_total"], 2)
        self.assertEqual([row["id"] for row in report["subjects"]], [56706, 999999999])
        self.assertEqual(set(report["subjects"][0]), {"id", "type", "name"})
        report = json.loads((self.root / "data/imports/bangumi/catalog-86981.json").read_text())
        self.assertFalse(report["content_complete"])
        self.assertEqual(report["record_count"], 2)
        self.assertEqual(report["unreturned_item_count"], 1)

    def test_unreadable_webpage_does_not_block_draft_or_overwrite_manual_character(self):
        fetcher = Mock()
        fetcher.get.return_value = b"<h1>Login required</h1>"
        with redirect_stdout(StringIO()):
            result = catalog.import_index(FakeApi(info=metadata(total=3)), 86981, self.root, fetcher=fetcher)
        self.assertEqual(result, "created")
        target = self.root / "content/posts/bangumi-index-86981/index.md"
        target.write_text(target.read_text() + "\n[[bangumi:character:100656]]\n\n我手动补入的人物评语\n")
        original = target.read_bytes()
        with redirect_stdout(StringIO()):
            result = catalog.import_index(FakeApi(info=metadata(total=3)), 86981, self.root, fetcher=fetcher)
        self.assertEqual(result, "candidate")
        self.assertEqual(target.read_bytes(), original)
        self.assertIn("我手动补入的人物评语", (self.root / ".work/bangumi-catalog/86981/changes.diff").read_text())

    def test_incomplete_api_pagination_and_impossible_totals_still_stop(self):
        class BrokenPage(FakeApi):
            def get(self, path):
                value = super().get(path)
                if "/subjects?" in path:
                    value["data"] = []
                return value
        for api in [BrokenPage(), FakeApi(info=metadata(total=1))]:
            with self.subTest(api=type(api).__name__), self.assertRaises(ValueError):
                self.run_import(api)
        self.assertFalse((self.root / "content").exists())

    def test_mismatch_diagnostic_never_serializes_unexpected_api_fields(self):
        info = metadata(total=3)
        info["unexpected"] = "private-response-field"
        api = FakeApi(info=info)
        api.rows[0]["unexpected"] = "private-response-field"
        self.run_import(api)
        report = (self.root / ".work/bangumi-catalog/86981/diagnostic.json").read_text()
        self.assertNotIn("private-response-field", report)

    def test_subject_api_cannot_change_an_item_namespace(self):
        api = FakeApi()
        api.rows[0]["kind"] = "person"
        self.run_import(api)
        text = (self.root / "content/posts/bangumi-index-86981/index.md").read_text()
        self.assertIn("[[bangumi:56706]]", text)
        self.assertNotIn("[[bangumi:person:56706]]", text)

    def test_confirmed_character_import_fetches_profile_keeps_comment_in_markdown(self):
        work = self.root / ".work/bangumi-catalog/86981"
        work.mkdir(parents=True)
        supplement = {"source": "user_confirmed_screenshot", "index_id": 86981, "username": "seiran", "title": "目录试验",
                      "expected_total": 3, "expected_subject_count": 2, "placement": "after_subjects",
                      "items": [{"kind": "character", "id": 100656, "name": "Arueshalae", "comment": "目录独有的年度评语\n第二行"}]}
        (work / "supplement.json").write_text(json.dumps(supplement))
        class CharacterAPI(FakeApi):
            def get(self, path):
                if path == "/v0/characters/100656":
                    return {"id": 100656, "name": "Arueshalae", "summary": "角色公共资料", "infobox": [],
                            "images": {"medium": "https://lain.bgm.tv/pic/crt/m/example.jpg"}}
                return super().get(path)
        class Images:
            def get(self, url, limit):
                return (bangumi.ROOT / "data/bangumi/thumbnails/character-100656.jpg").read_bytes()
        before = (self.root / "data/bangumi/56706.json").read_bytes()
        with redirect_stdout(StringIO()):
            status = catalog.import_index(CharacterAPI(info=metadata(total=3)), 86981, self.root, fetcher=Images())
        self.assertEqual(status, "created")
        text = (self.root / "content/posts/bangumi-index-86981/index.md").read_text()
        self.assertIn('"character:100656"', text)
        self.assertIn('[[bangumi:character:100656]]', text)
        self.assertIn("目录独有的年度评语\n第二行", text)
        entity = (self.root / "data/bangumi/characters/100656.json").read_text()
        self.assertNotIn("目录独有的年度评语", entity)
        self.assertEqual((self.root / "data/bangumi/56706.json").read_bytes(), before)
        self.assertTrue((self.root / "data/bangumi/thumbnails/character-100656.jpg").is_file())
        self.assertFalse((work / "supplement.json").exists())
        self.assertFalse((work / "diagnostic.json").exists())
        report = json.loads((self.root / "data/imports/bangumi/catalog-86981.json").read_text())
        self.assertEqual(report["record_count"], 3)
        self.assertEqual(report["ordered_subject_ids"], [56706, 999999999])
        self.assertEqual(report["ordered_items"][-1], {"kind": "character", "id": 100656})

    def test_public_webpage_discovers_entities_without_a_manual_supplement(self):
        page = '''<h1>目录试验</h1><div id="columnSubjectBrowserA">
<div class="grp_box"><a href="/user/seiran">作者</a>更新 2025-12-30 23:36</div>
<div id="indexCatBox"><a href="/index/86981">全部 3</a></div>
<li id="item_56706"><h3><a href="/subject/56706">作品</a></h3></li>
<div id="item_character56706"><h3><a href="/character/56706">角色</a></h3>
<div class="comment-box"><div class="text">角色年度评语<br>第二行</div></div></div>
<div id="item_person56706"><h3><a href="/person/56706">人物</a></h3>
<div class="comment-box"><div class="text">人物年度评语</div></div></div></div>'''
        class MixedAPI(FakeApi):
            def get(self, path):
                if path in {"/v0/characters/56706", "/v0/persons/56706"}:
                    return {"id": 56706, "name": "真实资料接口的测试响应", "summary": "公开简介", "infobox": [],
                            "images": {"medium": "https://lain.bgm.tv/pic/crt/m/example.jpg"}}
                return super().get(path)
        class WebAndImages:
            def get(self, url, limit):
                if url == "https://bangumi.tv/index/86981":
                    return page.encode()
                return (bangumi.ROOT / "data/bangumi/thumbnails/character-100656.jpg").read_bytes()
        api = MixedAPI(info=metadata(total=3), rows=FakeApi().rows[:1])
        with redirect_stdout(StringIO()):
            self.assertEqual(catalog.import_index(api, 86981, self.root, fetcher=WebAndImages()), "created")
        article = (self.root / "content/posts/bangumi-index-86981/index.md").read_text()
        for kind in ["character", "person"]:
            self.assertIn(f"[[bangumi:{kind}:56706]]", article)
            self.assertTrue((self.root / f"data/bangumi/{kind}s/56706.json").exists())
        self.assertIn("角色年度评语\n第二行", article)
        self.assertIn("人物年度评语", article)
        report = json.loads((self.root / "data/imports/bangumi/catalog-86981.json").read_text())
        self.assertTrue(report["content_complete"])
        self.assertEqual(report["extra_entries_source"], "public_catalog_html")

    def test_unavailable_entity_keeps_link_and_comment_but_auth_errors_stop(self):
        rows = [*FakeApi().rows, {"kind": "character", "id": 100656, "name": "Arueshalae", "comment": "网页里的完整评语"}]
        class UnavailableCharacter(FakeApi):
            status = 404
            def get(self, path):
                if path == "/v0/characters/100656":
                    raise ApiError(self.status, "测试不可用")
                return super().get(path)
        api = UnavailableCharacter(info=metadata(total=3))
        with patch.object(catalog, "complete_catalog", return_value=(rows, "public_catalog_html")), redirect_stdout(StringIO()):
            self.assertEqual(catalog.import_index(api, 86981, self.root), "created")
        target = self.root / "content/posts/bangumi-index-86981/index.md"
        article = target.read_text()
        self.assertIn("https://bangumi.tv/character/100656", article)
        self.assertIn("网页里的完整评语", article)
        self.assertNotIn("[[bangumi:character:100656]]", article)
        report = json.loads((self.root / "data/imports/bangumi/catalog-86981.json").read_text())
        self.assertEqual([(item["entity_type"], item["entity_id"]) for item in report["pending_entities"]],
                         [("subject", 999999999), ("character", 100656)])
        self.assertTrue(report["content_complete"])
        api.status = 401
        with patch.object(catalog, "complete_catalog", return_value=(rows, "public_catalog_html")), redirect_stdout(StringIO()), self.assertRaises(ApiError):
            catalog.import_index(api, 86981, self.root)
        self.assertEqual(target.read_text(), article)

    def test_wrong_or_stale_supplement_cannot_bypass_completeness(self):
        work = self.root / ".work/bangumi-catalog/86981"
        work.mkdir(parents=True)
        path = work / "supplement.json"
        source = {"source": "user_confirmed_screenshot", "index_id": 86981, "username": "seiran", "title": "目录试验",
                  "expected_total": 3, "expected_subject_count": 2, "placement": "after_subjects",
                  "items": [{"kind": "character", "id": 100656, "name": "角色", "comment": "评语"}]}
        for field, value in [("index_id", 1), ("username", "other"), ("expected_total", 9), ("items", [])]:
            wrong = {**source, field: value}
            path.write_text(json.dumps(wrong))
            with self.assertRaises(ValueError):
                complete_catalog(metadata(total=3), FakeApi().rows, self.root, "seiran")

    def test_duplicate_ids_wrong_author_and_missing_dates_are_rejected(self):
        apis = [FakeApi(rows=[{"id": 56706, "type": 4, "name": "x", "comment": ""}] * 2)]
        for field, value in [("creator", {"username": "other"}), ("created_at", "2025-12-30"), ("desc", None)]:
            info = metadata()
            info[field] = value
            apis.append(FakeApi(info=info))
        for api in apis:
            with self.subTest(api=api.info), self.assertRaises(ValueError):
                self.run_import(api)
        self.assertFalse((self.root / "content").exists())

    def test_pagination_keeps_source_order(self):
        rows = [{"id": key, "type": 1, "name": str(key), "comment": str(key)} for key in range(105, 44, -1)]
        with redirect_stdout(StringIO()):
            _, actual = catalog.read_index(FakeApi(metadata(len(rows)), rows), 86981, "seiran")
        self.assertEqual(actual, rows)

    def test_source_changes_block_import(self):
        class ChangingApi(FakeApi):
            count = 0
            def get(self, path):
                value = super().get(path)
                if path == "/v0/indices/86981":
                    self.count += 1
                    if self.count > 1:
                        value['desc'] = 'new description'
                return value
        with self.assertRaisesRegex(ValueError, "抓取期间变化"):
            self.run_import(ChangingApi())
        self.assertFalse((self.root / "content").exists())

    def test_source_text_cannot_inject_html_or_remote_images(self):
        value = catalog.literal_markdown('<script>alert(1)</script>\n![image](https://example.com/image.jpg)\n[unknown]keep[/unknown]')
        self.assertNotIn('<script>', value)
        self.assertIn('&lt;script&gt;', value)
        self.assertIn(r'\!\[image\]', value)
        self.assertIn(r'\[unknown\]keep\[/unknown\]', value)

    def test_api_allowlist_accepts_only_expected_read_paths(self):
        client = ApiClient("test-secret-token", delay=0)
        calls = []
        def receive(request, timeout):
            calls.append(request)
            return BytesIO(b'{}')
        with patch.object(client._opener, "open", side_effect=receive):
            client.get('/v0/indices/86981')
            client.get('/v0/indices/86981/subjects?limit=50&offset=50')
            client.get('/v0/characters/100656')
            client.get('/v0/persons/100656')
            for path in ['/v0/indices/86981/collect', '/v0/indices/86981?token=secret', '/v0/indices/86981/subjects?limit=50&offset=0&token=secret']:
                with self.assertRaises(ValueError):
                    client.get(path)
        self.assertEqual(len(calls), 4)
        self.assertTrue(all(request.get_method() == 'GET' for request in calls))

    def annual_config(self):
        (self.root / "config").mkdir(exist_ok=True)
        shutil.copy2(bangumi.ROOT / "config/bangumi-annual-catalogs.json", self.root / "config/bangumi-annual-catalogs.json")

    def test_annual_batch_only_imports_selected_missing_articles_with_one_client(self):
        self.annual_config()
        self.run_import()
        existing = self.root / "content/posts/bangumi-index-86981/index.md"
        existing.write_text(existing.read_text() + "\n本地修改\n")
        before = existing.read_bytes()
        api = object()
        factory = Mock(return_value=api)
        with patch.object(catalog, "import_index", return_value="created") as migrate, redirect_stdout(StringIO()):
            result = catalog.import_annual(self.root, factory)
        self.assertEqual(result, {"created": [42127, 51838, 66789], "kept": [86981]})
        self.assertEqual([call.args for call in migrate.call_args_list], [(api, key, self.root, "seiran") for key in [42127, 51838, 66789]])
        factory.assert_called_once_with()
        self.assertEqual(existing.read_bytes(), before)

    def test_completed_annual_batch_does_not_request_credentials(self):
        self.annual_config()
        for key in [42127, 51838, 66789, 86981]:
            article = self.root / f"content/posts/bangumi-index-{key}/index.md"
            article.parent.mkdir(parents=True)
            article.write_text("本地文章")
        factory = Mock()
        with redirect_stdout(StringIO()):
            result = catalog.import_annual(self.root, factory)
        factory.assert_not_called()
        self.assertEqual(result["created"], [])

    def test_annual_failure_can_resume_without_overwriting_finished_articles(self):
        self.annual_config()
        finished = self.root / "content/posts/bangumi-index-42127/index.md"
        def migrate(api, key, root, username):
            if key == 51838:
                raise RuntimeError("HTTP 502")
            finished.parent.mkdir(parents=True)
            finished.write_text("已完成的草稿")
            return "created"
        factory = Mock(return_value=object())
        with patch.object(catalog, "import_index", side_effect=migrate), redirect_stdout(StringIO()), self.assertRaisesRegex(RuntimeError, "HTTP 502"):
            catalog.import_annual(self.root, factory)
        with patch.object(catalog, "import_index", return_value="created") as retry, redirect_stdout(StringIO()):
            catalog.import_annual(self.root, factory)
        self.assertEqual([call.args[1] for call in retry.call_args_list], [51838, 66789, 86981])
        self.assertEqual(finished.read_text(), "已完成的草稿")

    def test_invalid_annual_selection_fails_before_authentication(self):
        self.annual_config()
        config = self.root / "config/bangumi-annual-catalogs.json"
        plan = json.loads(config.read_text())
        plan["catalogs"].append(plan["catalogs"][0])
        config.write_text(json.dumps(plan))
        factory = Mock()
        with self.assertRaisesRegex(ValueError, "重复"):
            catalog.import_annual(self.root, factory)
        factory.assert_not_called()

    def test_partial_catalog_does_not_block_later_selected_years(self):
        self.annual_config()
        self.run_import()  # Existing 2025 draft remains unchanged.
        existing = self.root / "content/posts/bangumi-index-86981/index.md"
        before = existing.read_bytes()
        def migrate(api, key, root, username):
            if key == 51838:
                # The real import path above saves a draft and reports missing extras.
                text = "部分导入的草稿，人物待作者补入"
            else:
                text = "已完成的草稿"
            article = root / f"content/posts/bangumi-index-{key}/index.md"
            article.parent.mkdir(parents=True)
            article.write_text(text)
            return "created"
        factory = Mock(return_value=object())
        with patch.object(catalog, "import_index", side_effect=migrate) as run, redirect_stdout(StringIO()):
            result = catalog.import_annual(self.root, factory)
        self.assertEqual([call.args[1] for call in run.call_args_list], [42127, 51838, 66789])
        self.assertTrue((self.root / "content/posts/bangumi-index-66789/index.md").is_file())
        self.assertTrue((self.root / "content/posts/bangumi-index-51838/index.md").exists())
        self.assertEqual(result["created"], [42127, 51838, 66789])
        self.assertEqual(existing.read_bytes(), before)
        factory.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
