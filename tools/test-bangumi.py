"""Data-loss and validation regression checks for the plaintext collection store."""

from copy import deepcopy
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import bangumi


class BangumiStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = bangumi.read_records(bangumi.ROOT / "data/bangumi")
        cls.schema = bangumi.read_json(bangumi.SCHEMA_FILE)

    def validate(self, record):
        bangumi.validate_record(record, bangumi.ROOT / "data/bangumi" / f"{record['subject_id']}.json", self.schema)

    def test_json_sqlite_sql_restore_all_fields(self):
        records = deepcopy(self.records)
        records[0]["collection"].update({
            "rating": None,
            "tags": ["含空格的标签", "O'Reilly", "中文🎮"],
            "comment": "第一行\n第二行：'quoted' \\\n\"引号\"; DROP TABLE subjects; -- <b>原文</b> 🎮",
        })
        self.validate(records[0])
        with tempfile.TemporaryDirectory(prefix="bangumi-test-") as temporary:
            output = Path(temporary)
            bangumi.export_database(records, output)
            with closing(sqlite3.connect(output / "bangumi.sqlite")) as database:
                self.assertEqual(bangumi.restore_records(database), records)
                self.assertIsNone(database.execute("SELECT rating FROM collections ORDER BY subject_id").fetchone()[0])
            sql = (output / "bangumi.sql").read_text(encoding="utf-8")
            with closing(sqlite3.connect(":memory:")) as database:
                database.execute("PRAGMA foreign_keys = ON")
                database.executescript(sql)
                self.assertEqual(bangumi.restore_records(database), records)
                self.assertEqual(database.execute("PRAGMA foreign_key_check").fetchall(), [])
            bangumi.export_database(records, output)
            self.assertEqual(sql, (output / "bangumi.sql").read_text(encoding="utf-8"))
            self.assertEqual(sorted(p.name for p in output.iterdir()), ["bangumi.sql", "bangumi.sqlite"])

    def test_null_rating_empty_comment_and_tags_are_distinct(self):
        record = deepcopy(self.records[0])
        record["collection"].update(rating=None, comment="", tags=[])
        self.validate(record)
        with closing(sqlite3.connect(":memory:")) as database:
            bangumi.create_database(database, [record])
            self.assertEqual(bangumi.restore_records(database), [record])

    def test_saved_sql_preserves_crlf_cr_lf_nul_and_unicode(self):
        record = deepcopy(self.records[0])
        record['subject']['name'] = "中文\r\nTitle 'quote' 🎮"
        record['subject']['info'] = "a\rb\nc"
        record['collection']['comment'] = "第一行\r\n第二行\r第三行\n零\0字符 'quoted'"
        record['collection']['tags'] = ["含\r\n换行", "含\0字符"]
        self.validate(record)
        with tempfile.TemporaryDirectory(prefix='bangumi-newline-test-') as directory:
            output = Path(directory)
            bangumi.export_database([record], output)
            sql = (output / 'bangumi.sql').read_text(encoding='utf-8')
            self.assertNotIn('\r', sql)
            self.assertNotIn('\0', sql)
            for text in [sql, sql.replace('\n', '\r\n')]:
                with self.subTest(windows_lines='\r\n' in text), closing(sqlite3.connect(':memory:')) as database:
                    database.executescript(text)
                    self.assertEqual(bangumi.restore_records(database), [record])

    def test_invalid_records_fail_instead_of_silently_losing_fields(self):
        changes = [
            ("collection", "rating", 0),
            ("collection", "rating", 11),
            ("collection", "rating", True),
            ("collection", "rating", "9"),
            ("collection", "private", True),
            ("collection", "status", "wish"),
            ("collection", "tags", ["PC", "PC"]),
            ("collection", "date", "2026-02-30"),
            ("collection", "date_raw", "2026-1-1"),
            ("collection", "unexpected_field", "cannot disappear"),
            ("source", "url", "https://bangumi.tv/game/list/someone-else/collect"),
            ("subject", "url", "https://bangumi.tv/subject/0"),
        ]
        for section, key, value in changes:
            with self.subTest(section=section, key=key, value=value):
                record = deepcopy(self.records[0])
                record[section][key] = value
                with self.assertRaises(ValueError):
                    self.validate(record)

    def test_missing_rating_is_not_assumed_unrated(self):
        record = deepcopy(self.records[0])
        del record["collection"]["rating"]
        with self.assertRaises(ValueError):
            self.validate(record)

    def test_filename_key_mismatch(self):
        with self.assertRaises(ValueError):
            bangumi.validate_record(self.records[0], Path("0.json"), self.schema)

    def test_cover_must_exist_inside_thumbnail_directory(self):
        record = deepcopy(self.records[0])
        for local_path in ["../outside.jpg", "/outside.jpg", "missing.jpg", "thumbnails/0.jpg"]:
            with self.subTest(local_path=local_path):
                record["subject"]["cover"]["local_path"] = local_path
                with self.assertRaises(ValueError):
                    self.validate(record)

    def test_missing_and_oversize_thumbnail_fail(self):
        record = deepcopy(self.records[0])
        record["subject"]["cover"]["local_path"] = f"thumbnails/{record['subject_id']}.jpg"
        with tempfile.TemporaryDirectory(prefix="bangumi-image-test-") as temporary:
            root = Path(temporary)
            path = root / f"{record['subject_id']}.json"
            image = root / record["subject"]["cover"]["local_path"]
            image.parent.mkdir()
            with self.assertRaises(ValueError):
                bangumi.validate_record(record, path, self.schema)
            image.write_bytes(b'x' * 3_000_001)
            with self.assertRaises(ValueError):
                bangumi.validate_record(record, path, self.schema)

    def test_thumbnail_paths_survive_whole_folder_move(self):
        import shutil
        with tempfile.TemporaryDirectory(prefix="bangumi-move-test-") as temporary:
            target = Path(temporary) / "raw"
            shutil.copytree(bangumi.ROOT / "data/bangumi", target)
            self.assertEqual(bangumi.read_records(target), self.records)

    def test_duplicate_json_keys_fail(self):
        with self.assertRaises(ValueError):
            json.loads('{"rating": 9, "rating": null}', object_pairs_hook=bangumi.unique_object)

    def test_unknown_schema_keyword_fails(self):
        schema = deepcopy(self.schema)
        schema["properties"]["collection"]["properties"]["rating"]["not"] = {"const": 9}
        with self.assertRaises(ValueError):
            bangumi.check_schema_definition(schema)

    def test_export_has_no_implicit_output_directory(self):
        with tempfile.TemporaryDirectory(prefix="bangumi-no-export-") as directory:
            result = subprocess.run([sys.executable, "-B", str(bangumi.ROOT / "tools/bangumi.py"), "export"],
                                    cwd=directory, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("显式指定 --output-dir", result.stderr)
            self.assertEqual(list(Path(directory).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
