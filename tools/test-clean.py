"""Verify cleanup boundaries using disposable directories, never the real site."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import clean


class CleanTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="blog-clean-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "project"
        self.root.mkdir()
        self.sources = (
            "content/posts/article/index.md", "content/posts/article/images/cover.jpg",
            "media/original.png", "data/bangumi/123.json", "data/imports/report.json",
            "docs/rebuild.md", "schemas/bangumi/record.json", "tools/fixtures/example.md",
            ".git/config", ".env", ".local/bangumi/private.json", ".tools/node/bin/node",
            ".venv/bin/python", "node_modules/astro/package.json",
            ".tools/python/__pycache__/runtime.pyc", "library-read-pending/source.md",
        )
        for name in self.sources:
            self.write(name, "keep " + name)
        for name in (
            ".work/preview-dist/index.html", ".work/download/image.jpg", ".work/build.log",
            "dist/index.html", ".cache/npm/cache", ".cache/uv/cache", ".cache/astro/cache",
            ".cache/astro-preview/cache", ".astro/content.d.ts", "node_modules/.vite/cache",
            "node_modules/.vite-temp/cache", ".DS_Store", "schemas/.DS_Store",
            "tools/__pycache__/module.pyc", "tools/legacy.pyc", "site/legacy.pyo",
        ):
            self.write(name, "temporary")
        (self.root / "library-read-empty").mkdir()

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
        return path

    def run_clean(self, **kwargs):
        output = io.StringIO()
        with redirect_stdout(output):
            clean.clean(self.root, **kwargs)
        return output.getvalue()

    def assert_sources_preserved(self):
        for name in self.sources:
            self.assertEqual((self.root / name).read_text(encoding="utf-8"), "keep " + name)

    def snapshot(self, root):
        return {str(p.relative_to(root)): p.read_bytes() if p.is_file() else None
                for p in root.rglob("*")}

    def test_stopped_cleanup_removes_only_generated_files_and_is_repeatable(self):
        self.run_clean()
        for name in (".work", "dist", ".cache", ".astro", "node_modules/.vite",
                     "node_modules/.vite-temp", ".DS_Store", "schemas/.DS_Store",
                     "tools/__pycache__", "tools/legacy.pyc", "site/legacy.pyo", "library-read-empty"):
            self.assertFalse((self.root / name).exists(), name)
        self.assert_sources_preserved()
        after = self.snapshot(self.root)
        self.assertIn("没有可清理", self.run_clean())
        self.assertEqual(self.snapshot(self.root), after)

    def test_dry_run_lists_targets_without_modifying_files_or_directories(self):
        before = self.snapshot(self.root)
        output = self.run_clean(dry_run=True)
        self.assertIn("将清理：.work", output)
        self.assertIn("将清理：library-read-empty", output)
        self.assertEqual(self.snapshot(self.root), before)

    def test_running_dev_keeps_preview_caches_but_removes_old_outputs(self):
        self.write(".astro/dev.json", json.dumps({"pid": os.getpid()}))
        self.run_clean()
        for name in (".astro/dev.json", ".astro/content.d.ts", ".cache/astro/cache",
                     ".cache/astro-preview/cache", "node_modules/.vite/cache"):
            self.assertTrue((self.root / name).exists(), name)
        for name in (".work", "dist", ".cache/npm", ".cache/uv"):
            self.assertFalse((self.root / name).exists(), name)
        self.assert_sources_preserved()

    def test_running_static_preview_keeps_its_site_outputs(self):
        self.write(".astro/preview.json", json.dumps({"pid": os.getpid()}))
        self.run_clean()
        for name in (".astro/preview.json", "dist/index.html", ".work/preview-dist/index.html"):
            self.assertTrue((self.root / name).exists(), name)
        self.assertFalse((self.root / ".work/download").exists())
        self.assertFalse((self.root / ".work/build.log").exists())
        self.assert_sources_preserved()

    def test_unreadable_or_invalid_preview_state_preserves_outputs(self):
        for value in ("{", "[]", '{"pid": -1}', '{"pid": true}', '{"pid": "123"}'):
            with self.subTest(value=value):
                self.write(".astro/preview.json", value)
                self.run_clean()
                self.assertTrue((self.root / "dist/index.html").exists())
        self.write(".astro/preview.json", '{"pid": 123}')
        with patch.object(clean.os, "kill", side_effect=PermissionError):
            self.run_clean()
        self.assertTrue((self.root / "dist/index.html").exists())

    def test_stale_preview_pid_allows_cache_cleanup(self):
        self.write(".astro/preview.json", '{"pid": 123}')
        with patch.object(clean.os, "kill", side_effect=ProcessLookupError):
            self.run_clean()
        self.assertFalse((self.root / ".astro").exists())
        self.assertFalse((self.root / "dist").exists())

    def test_symlinks_never_delete_files_in_their_targets(self):
        outside = Path(self.temporary.name) / "outside"
        (outside / ".vite").mkdir(parents=True)
        (outside / ".DS_Store").write_text("keep", encoding="utf-8")
        (outside / ".vite/cache").write_text("keep", encoding="utf-8")
        before = self.snapshot(outside)
        for name in (".cache", "node_modules"):
            shutil.rmtree(self.root / name)
            (self.root / name).symlink_to(outside, target_is_directory=True)
        for name in (".work/download/link", "content/linked", "library-read-link"):
            (self.root / name).symlink_to(outside, target_is_directory=True)
        self.run_clean()
        self.assertEqual(self.snapshot(outside), before)
        self.assertTrue((self.root / "node_modules").is_symlink())
        self.assertTrue((self.root / "content/linked").is_symlink())
        self.assertTrue((self.root / "library-read-link").is_symlink())
        self.assertFalse((self.root / ".cache").is_symlink())


if __name__ == "__main__":
    unittest.main()
