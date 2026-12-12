"""Exercise publication against temporary local Git repositories, never GitHub."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import deploy


class DeployTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="blog-deploy-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        # Isolate tests from the author's Git identity, hooks and signing setup.
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "Test", "GIT_COMMITTER_NAME": "Test",
                    "GIT_AUTHOR_EMAIL": "test@example.invalid", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
        self.source = self.root / "source"
        self.source.mkdir()
        self.git(self.source, "init", "--quiet")
        self.git(self.source, "symbolic-ref", "HEAD", "refs/heads/main")
        self.sha = self.commit_source("first")
        self.upstream = self.root / "source.git"
        self.git(self.root, "clone", "--quiet", "--bare", str(self.source), str(self.upstream))
        self.target = self.root / "pages.git"
        self.git(self.root, "clone", "--quiet", "--bare", str(self.source), str(self.target))
        self.git(self.target, "branch", "-m", "main", "master")
        self.master = self.git(self.target, "rev-parse", "master")
        self.dist = self.root / "dist"
        self.dist.mkdir()
        (self.dist / "index.html").write_text("new home", encoding="utf-8")
        (self.dist / "404.html").write_text("not found", encoding="utf-8")
        (self.dist / ".nojekyll").touch()
        (self.dist / "_astro").mkdir()
        (self.dist / "_astro/site.css").write_text("body {}", encoding="utf-8")

    def git(self, directory, *args):
        return deploy.git(directory, *args, env=self.env).stdout.strip()

    def commit_source(self, text):
        (self.source / "article.md").write_text(text, encoding="utf-8")
        self.git(self.source, "add", "--all")
        self.git(self.source, "commit", "--quiet", "-m", text)
        return self.git(self.source, "rev-parse", "HEAD")

    def advance_source(self):
        self.sha = self.commit_source("second")
        self.git(self.source, "push", "--quiet", str(self.upstream), "main")

    def publish(self):
        return deploy.publish(self.source, self.dist, str(self.upstream), str(self.target), self.sha, env=self.env)

    def test_first_publication_keeps_master_and_contains_only_the_site(self):
        self.assertEqual(self.publish()[0], "published")
        self.assertEqual(self.git(self.target, "rev-parse", "master"), self.master)
        self.assertEqual(self.git(self.target, "ls-tree", "-r", "--name-only", "gh-pages").splitlines(),
                         [".nojekyll", "404.html", "_astro/site.css", "index.html"])
        self.assertIn(f"Source-Commit: {self.sha}", self.git(self.target, "log", "-1", "--format=%B", "gh-pages"))
        self.assertEqual(self.git(self.source, "status", "--porcelain"), "")

    def test_update_removes_old_files_and_retains_history(self):
        self.publish()
        previous = self.git(self.target, "rev-parse", "gh-pages")
        self.advance_source()
        (self.dist / "_astro/site.css").unlink()
        (self.dist / "_astro/renamed.css").write_text("body { color: red; }", encoding="utf-8")
        self.assertEqual(self.publish()[0], "published")
        self.assertEqual(self.git(self.target, "rev-parse", "gh-pages^"), previous)
        self.assertNotIn("_astro/site.css", self.git(self.target, "ls-tree", "-r", "--name-only", "gh-pages"))
        self.assertEqual(self.git(self.target, "rev-parse", "master"), self.master)

    def test_identical_output_does_not_create_a_commit(self):
        self.publish()
        previous = self.git(self.target, "rev-parse", "gh-pages")
        self.advance_source()
        self.assertEqual(self.publish()[0], "unchanged")
        self.assertEqual(self.git(self.target, "rev-parse", "gh-pages"), previous)

    def test_old_workflow_is_skipped(self):
        self.publish()
        previous = self.git(self.target, "rev-parse", "gh-pages")
        old = self.sha
        self.advance_source()
        self.git(self.source, "checkout", "--quiet", old)
        self.sha = old
        (self.dist / "index.html").write_text("stale build", encoding="utf-8")
        self.assertEqual(self.publish()[0], "skipped")
        self.assertEqual(self.git(self.target, "rev-parse", "gh-pages"), previous)

    def test_source_advancing_during_publication_is_skipped(self):
        self.publish()
        previous = self.git(self.target, "rev-parse", "gh-pages")
        (self.dist / "index.html").write_text("changed build", encoding="utf-8")
        original = deploy.remote_head
        calls = 0

        def remote_head(directory, url, branch, env):
            nonlocal calls
            if url == str(self.upstream):
                calls += 1
                if calls == 2:
                    self.advance_source()
            return original(directory, url, branch, env)

        with patch.object(deploy, "remote_head", side_effect=remote_head):
            self.assertEqual(self.publish()[0], "skipped")
        self.assertEqual(self.git(self.target, "rev-parse", "gh-pages"), previous)

    def test_racing_target_update_is_not_overwritten(self):
        self.publish()
        competitor = self.root / "competitor"
        self.git(self.root, "clone", "--quiet", "--branch", "gh-pages", str(self.target), str(competitor))
        (competitor / "index.html").write_text("another release", encoding="utf-8")
        self.git(competitor, "add", "--all")
        self.git(competitor, "commit", "--quiet", "-m", "concurrent release")
        competitor_sha = self.git(competitor, "rev-parse", "HEAD")
        (self.dist / "index.html").write_text("racing build", encoding="utf-8")
        original = deploy.git

        def git(directory, *args, **kwargs):
            if args[0] == "push" and Path(directory) != competitor:
                original(competitor, "push", "--quiet", "origin", "gh-pages", env=self.env)
            return original(directory, *args, **kwargs)

        with patch.object(deploy, "git", side_effect=git):
            with self.assertRaisesRegex(deploy.DeployError, "push 失败"):
                self.publish()
        self.assertEqual(self.git(self.target, "rev-parse", "gh-pages"), competitor_sha)

    def test_uncommitted_source_is_rejected(self):
        (self.source / "unsaved.md").write_text("not committed", encoding="utf-8")
        with self.assertRaisesRegex(deploy.DeployError, "未提交"):
            self.publish()
        self.assertEqual(self.git(self.target, "branch", "--list", "gh-pages"), "")

    def test_source_history_cannot_be_rewound_over_a_new_release(self):
        old = self.sha
        self.publish()
        self.advance_source()
        (self.dist / "index.html").write_text("second release", encoding="utf-8")
        self.publish()
        previous = self.git(self.target, "rev-parse", "gh-pages")
        self.git(self.source, "checkout", "--quiet", old)
        self.git(self.upstream, "update-ref", "refs/heads/main", old)
        self.sha = old
        with self.assertRaisesRegex(deploy.DeployError, "早于现有版本"):
            self.publish()
        self.assertEqual(self.git(self.target, "rev-parse", "gh-pages"), previous)

    def test_missing_output_symlinks_and_git_metadata_are_rejected(self):
        (self.dist / ".nojekyll").unlink()
        with self.assertRaisesRegex(deploy.DeployError, "缺少 .nojekyll"):
            self.publish()
        (self.dist / ".nojekyll").touch()
        link = self.dist / "linked"
        link.symlink_to(self.source, target_is_directory=True)
        with self.assertRaisesRegex(deploy.DeployError, "符号链接"):
            self.publish()
        link.unlink()
        (self.dist / ".git").mkdir()
        with self.assertRaisesRegex(deploy.DeployError, "混入"):
            self.publish()
        self.assertEqual(self.git(self.target, "branch", "--list", "gh-pages"), "")

    def test_local_and_pull_request_invocations_cannot_publish(self):
        valid = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": deploy.SOURCE_REPOSITORY,
                 "GITHUB_REF": "refs/heads/main", "GITHUB_EVENT_NAME": "push"}
        deploy.check_workflow(valid)
        for invalid in ({}, {**valid, "GITHUB_EVENT_NAME": "pull_request"},
                        {**valid, "GITHUB_REF": "refs/heads/other"},
                        {**valid, "GITHUB_REPOSITORY": "someone/fork"}):
            with self.subTest(environment=invalid):
                with self.assertRaises(deploy.DeployError):
                    deploy.check_workflow(invalid)


if __name__ == "__main__":
    unittest.main()
