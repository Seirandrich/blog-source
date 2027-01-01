from contextlib import closing, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import bangumi
from bangumi_auth import ApiError
import bangumi_entities as entities


IMAGE = (bangumi.ROOT / "data/bangumi/thumbnails/character-100656.jpg").read_bytes()
URL = "https://lain.bgm.tv/r/400/pic/crt/l/f5/15/100656_crt_DTPl7.jpg?r=1635557919"


class API:
    def __init__(self):
        self.calls = []
        self.raw = {"id": 56706, "name": "角色原名", "summary": "简介\r\n'quoted'\0文本",
                    "infobox": [{"key": "简体中文名", "value": "角色名"}, {"key": "别名", "value": [{"v": "alias"}]}],
                    "images": {"medium": URL}, "unwanted": "do-not-copy"}
    def get(self, path):
        self.calls.append(path)
        if path == "/v0/me":
            return {"username": "seiran"}
        return deepcopy(self.raw)


class Images:
    def __init__(self, content=IMAGE):
        self.content, self.calls = content, []
    def get(self, url, limit):
        self.calls.append(url)
        return self.content


class EntityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="bangumi-entities-")
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "data/bangumi"
        self.directory.mkdir(parents=True)

    def sync(self, api=None, images=None, kind="character", index=51838):
        with redirect_stdout(StringIO()):
            return entities.sync_entity(api or API(), images or Images(), self.directory, kind, 56706, index)

    def test_namespaces_do_not_modify_subject_collections(self):
        subject = self.directory / "56706.json"
        subject.write_text("作品文件不可修改")
        character, pending = self.sync()
        person, _ = self.sync(kind="person")
        self.assertIsNone(pending)
        self.assertEqual(character["cover"]["local_path"], "../thumbnails/character-56706.jpg")
        self.assertEqual(person["cover"]["local_path"], "../thumbnails/person-56706.jpg")
        self.assertEqual(subject.read_text(), "作品文件不可修改")
        self.assertNotIn("collection", character)
        self.assertNotIn("unwanted", character)
        self.assertEqual(len(entities.read_entities(self.directory)), 2)

    def test_unchanged_entity_and_image_are_reused(self):
        api, images = API(), Images()
        self.sync(api, images)
        path = self.directory / "characters/56706.json"
        before = path.stat().st_mtime_ns
        self.sync(api, images)
        self.assertEqual(path.stat().st_mtime_ns, before)
        self.assertEqual(len(images.calls), 1)
        record, _ = self.sync(api, images, index=86981)
        self.assertEqual(record["source"]["catalog_ids"], [51838, 86981])

    def test_failed_replacement_preserves_old_cover_and_reports_pending(self):
        original, _ = self.sync()
        api = API()
        api.raw["images"]["medium"] = URL.replace("DTPl7", "changed")
        record, pending = self.sync(api, Images(b"<html>login</html>"))
        self.assertEqual(record["cover"], original["cover"])
        self.assertIsNotNone(pending)
        self.assertFalse(list(self.directory.rglob("*.part")))

    def test_missing_image_saves_explicit_null(self):
        api = API()
        api.raw["images"] = None
        record, pending = self.sync(api)
        self.assertIsNone(record["cover"]["local_path"])
        self.assertEqual(pending["reason"], "missing_source_url")

    def test_explicit_key_has_no_invented_catalog_and_preserves_existing_sources(self):
        record, _ = self.sync(index=None)
        self.assertEqual(record["source"]["catalog_ids"], [])
        self.sync(index=51838)
        record, _ = self.sync(index=None)
        self.assertEqual(record["source"]["catalog_ids"], [51838])

    def test_key_parser_accepts_subject_ids_and_rejects_invalid_keys_and_urls(self):
        for value, expected in [("character:100656", ("character", 100656)), ("person:56706", ("person", 56706)),
                                ("409702", ("subject", 409702)), ("subject:409702", ("subject", 409702)),
                                ("https://bangumi.tv/subject/409702", ("subject", 409702)),
                                ("https://bangumi.tv/character/100656", ("character", 100656)),
                                ("https://bgm.tv/person/56706/", ("person", 56706))]:
            self.assertEqual(entities.parse_key(value), expected)
        for value in ["0", "01", "-1", "9007199254740992", "unknown:56706", "subject:0", "character:0", "person:01", "person:9007199254740992",
                      "https://evil.example/person/1", "https://user@bangumi.tv/person/1", "https://bangumi.tv/person/1?token=secret"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                entities.parse_key(value)

    def test_batch_add_skips_unavailable_keys_and_does_not_modify_markdown(self):
        root = self.directory.parent.parent
        article = root / "content/posts/test/index.md"
        article.parent.mkdir(parents=True)
        article.write_text("我自己维护的目录")
        self.sync()  # Previously saved character survives a failed refresh.
        previous = (self.directory / "characters/56706.json").read_bytes()
        class PartialAPI(API):
            def get(self, path):
                if path == "/v0/characters/56706":
                    raise ApiError(404, "当前不可见")
                if path == "/v0/characters/123":
                    raise RuntimeError("暂时无法读取")
                return super().get(path)
        output = StringIO()
        with redirect_stdout(output):
            report = entities.add_entities(PartialAPI(), Images(), root, [("character", 56706), ("character", 123), ("person", 56706), ("person", 56706)])
        self.assertEqual(report["saved_count"], 1)
        self.assertEqual(report["unavailable_count"], 2)
        self.assertEqual((self.directory / "characters/56706.json").read_bytes(), previous)
        self.assertFalse((self.directory / "characters/123.json").exists())
        self.assertEqual(article.read_text(), "我自己维护的目录")
        self.assertIn("[[bangumi:person:56706]]", output.getvalue())
        self.assertNotIn("[[bangumi:character:123]]", output.getvalue())
        self.assertEqual(json.loads((root / "data/imports/bangumi/entities-latest.json").read_text()), report)
        self.assertFalse(list(root.rglob("*.sqlite")))

    def test_cli_mixes_numeric_subjects_and_typed_keys_and_deduplicates_by_kind(self):
        api = API()
        api.raw.update(type=3, images=None)
        with (patch.object(entities.bangumi, "ROOT", self.directory.parent.parent),
              patch.dict("os.environ", {"BGM_API_KEY": "entity-token"}, clear=True),
              patch("getpass.getpass") as prompt,
              patch.object(entities, "ApiClient", return_value=api) as client,
              patch.object(entities, "Fetcher", return_value=Images()), redirect_stdout(StringIO()) as output):
            entities.main(["56706", "subject:56706", "https://bgm.tv/subject/56706",
                           "character:56706", "person:56706", "--catalog", "66789"])
        prompt.assert_not_called()
        client.assert_called_once_with("entity-token")
        self.assertNotIn("entity-token", output.getvalue())
        self.assertEqual(api.calls, ["/v0/me", "/v0/subjects/56706", "/v0/characters/56706", "/v0/persons/56706"])
        self.assertFalse((self.directory / "56706.json").exists())
        for folder, key in [("subjects", "56706"), ("characters", "character:56706"), ("persons", "person:56706")]:
            record = bangumi.read_json(self.directory / folder / "56706.json")
            self.assertEqual(record["source"]["catalog_ids"], [66789])
            self.assertIn(f"[[bangumi:{key}]]", output.getvalue())

    def test_cli_unavailable_key_returns_normally_without_creating_fake_json(self):
        class MissingAPI(API):
            def get(self, path):
                if path != "/v0/me":
                    raise ApiError(404, "不可用")
                return super().get(path)
        root = self.directory.parent.parent
        with patch.object(entities.bangumi, "ROOT", root), patch.object(entities, "read_token", return_value="test-token"), \
             patch.object(entities, "ApiClient", return_value=MissingAPI()), patch.object(entities, "Fetcher", return_value=Images()), redirect_stdout(StringIO()):
            self.assertIsNone(entities.main(["character:56706"]))
        self.assertFalse((self.directory / "characters/56706.json").exists())

    def test_bad_key_is_rejected_before_token_prompt_and_bad_account_stops(self):
        with patch.object(entities, "read_token") as prompt, patch("sys.stderr", StringIO()), self.assertRaises(SystemExit):
            entities.main(["56706", "01"])
        prompt.assert_not_called()
        class WrongAccount(API):
            def get(self, path):
                return {"username": "someone-else"}
        with self.assertRaises(ValueError):
            entities.add_entities(WrongAccount(), Images(), self.directory.parent.parent, [("person", 56706)])
        self.assertFalse((self.directory / "persons/56706.json").exists())

    def test_expired_token_is_not_misreported_as_missing_entity(self):
        class Expired(API):
            def get(self, path):
                if path != "/v0/me":
                    raise ApiError(401, "Token 已过期")
                return super().get(path)
        with self.assertRaises(ApiError):
            entities.add_entities(Expired(), Images(), self.directory.parent.parent, [("person", 56706)])

    def test_reference_subject_preserves_type_and_cover_without_collection_fields(self):
        api = API()
        api.raw.update(type=1, name_cn="作品中文名", images={"common": "https://lain.bgm.tv/pic/cover/c/example.jpg"})
        record, pending = self.sync(api, kind="subject")
        self.assertIsNone(pending)
        self.assertEqual(record["subject_type"], "book")
        self.assertEqual(record["name_cn"], "作品中文名")
        self.assertEqual(record["cover"]["local_path"], "../thumbnails/subject-56706.jpg")
        self.assertFalse((self.directory / "56706.json").exists())
        self.assertNotIn("collection", record)
        self.assertNotIn("rating", record)
        path = self.directory / "subjects/56706.json"
        for field, value in [("subject_type", "invalid"), ("collection", {}), ("cover", {"source_url": URL, "local_path": None})]:
            invalid = {**record, field: value}
            with self.subTest(field=field), self.assertRaises(ValueError):
                entities.validate_entity(invalid, path)
        invalid = deepcopy(record)
        del invalid["subject_type"]
        with self.assertRaises(ValueError):
            entities.validate_entity(invalid, path)

    def test_untrusted_urls_and_cross_namespace_images_are_rejected(self):
        for url in ["https://evil.example/pic/crt/1.jpg", URL + "&token=secret", "https://user@lain.bgm.tv/pic/crt/1.jpg", "http://lain.bgm.tv/img/no_icon_subject.png"]:
            self.assertIsNone(entities.image_url(url))
        record, _ = self.sync()
        record["cover"]["local_path"] = "../thumbnails/56706.jpg"
        with self.assertRaises(ValueError):
            entities.validate_entity(record, self.directory / "characters/56706.json")

    def test_explicit_sql_export_round_trips_entities_and_cleans_temporary_database(self):
        self.sync()
        self.sync(kind="person")
        api = API()
        api.raw.update(type=3, name_cn="OST", images=None)
        self.sync(api, kind="subject")
        records = entities.read_entities(self.directory)
        with tempfile.TemporaryDirectory(prefix="entity-sql-export-") as temporary:
            output = Path(temporary)
            bangumi.export_database([], output, records)
            with closing(sqlite3.connect(output / "bangumi.sqlite")) as database:
                self.assertEqual(bangumi.restore_entities(database), records)
                self.assertEqual(database.execute("SELECT count(*) FROM collections").fetchone()[0], 0)
            with closing(sqlite3.connect(":memory:")) as database:
                database.executescript((output / "bangumi.sql").read_text())
                self.assertEqual(bangumi.restore_entities(database), records)
        self.assertFalse(list(self.directory.rglob("*.sqlite")))


if __name__ == "__main__":
    unittest.main()
