"""Offline tests for credential isolation and the authenticated cover probe."""

from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import Request

import bangumi
import bangumi_auth as auth


IMAGE = (bangumi.ROOT / "data/bangumi/thumbnails/56706.jpg").read_bytes()
URL = "https://lain.bgm.tv/r/400/pic/cover/l/00/00/test.jpg"


class FakeApi:
    def __init__(self, username="seiran", images=None):
        self.username, self.images, self.calls = username, images, []

    def get(self, path):
        self.calls.append(path)
        if path == "/v0/me":
            return {"username": self.username, "email": "not-for-export@example.com"}
        key = int(path.rsplit("/", 1)[1])
        return {"id": key, "nsfw": key == 491453, "images": self.images if self.images is not None else {"common": URL}}


class FakeImages:
    def __init__(self, content=IMAGE):
        self.content, self.calls = content, []

    def get(self, url, limit):
        self.calls.append(url)
        return self.content


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="bangumi-auth-test-")
        self.root = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)

    def run_probe(self, api=None, images=None):
        with redirect_stdout(StringIO()):
            return auth.probe(api or FakeApi(), images or FakeImages(), self.root)

    def test_probe_cli_uses_environment_token_without_prompting_or_saving_it(self):
        with (patch.dict("os.environ", {"BGM_API_KEY": "probe-token"}, clear=True),
              patch("sys.argv", ["bangumi_auth.py", "--output", str(self.root)]),
              patch.object(auth.getpass, "getpass") as prompt,
              patch.object(auth, "ApiClient", return_value=FakeApi()) as client,
              patch.object(auth, "Fetcher", return_value=FakeImages()),
              redirect_stdout(StringIO()) as output):
            auth.main()
        prompt.assert_not_called()
        client.assert_called_once_with("probe-token")
        self.assertNotIn("probe-token", output.getvalue())
        self.assertNotIn("probe-token", (self.root / "report.json").read_text())

    def test_missing_or_blank_environment_tokens_use_hidden_prompt(self):
        for env in [{}, {"BGM_API_KEY": "", "BGM_API_key": "  "}]:
            with (self.subTest(env=env), patch.dict("os.environ", env, clear=True),
                  patch.object(auth.getpass, "getpass", return_value=" manual-token ") as prompt):
                self.assertEqual(auth.read_token(), "manual-token")
                prompt.assert_called_once()

    def test_complete_probe_saves_only_minimal_report_and_images(self):
        report = self.run_probe()
        self.assertTrue(report["complete"])
        self.assertTrue(report["authenticated"])
        self.assertEqual([item["subject_id"] for item in report["subjects"]], [56706, 491453])
        self.assertEqual((self.root / "thumbnails/491453.jpg").read_bytes(), IMAGE)
        saved = (self.root / "report.json").read_text()
        self.assertNotIn("email", saved)
        self.assertNotIn("not-for-export", saved)
        self.assertEqual(json.loads(saved), report)
        self.assertFalse(list(self.root.rglob("*.part")))

    def test_wrong_account_stops_before_reading_subjects(self):
        api, images = FakeApi(username="another-user"), FakeImages()
        with self.assertRaises(ValueError):
            self.run_probe(api, images)
        self.assertEqual(api.calls, ["/v0/me"])
        self.assertEqual(images.calls, [])
        report = json.loads((self.root / "report.json").read_text())
        self.assertFalse(report["authenticated"])
        self.assertNotIn("another-user", json.dumps(report))

    def test_placeholder_is_not_downloaded(self):
        images = FakeImages()
        report = self.run_probe(FakeApi(images={"common": "https://lain.bgm.tv/img/no_icon_subject.png"}), images)
        self.assertTrue(report["authenticated"])
        self.assertFalse(report["complete"])
        self.assertEqual(images.calls, [])
        self.assertFalse((self.root / "thumbnails").exists())

    def test_bad_or_oversize_image_is_not_saved(self):
        for content in [b"<html>login</html>", b"x" * 3_000_001]:
            with self.subTest(size=len(content)):
                report = self.run_probe(images=FakeImages(content))
                self.assertFalse(report["complete"])
                self.assertFalse((self.root / "thumbnails").exists())

    def test_untrusted_image_origins_and_default_images_are_rejected(self):
        for url in ["https://example.com/pic/cover/x.jpg", "https://lain.bgm.tv.evil/pic/cover/x.jpg",
                    "https://name@lain.bgm.tv/pic/cover/x.jpg", "https://lain.bgm.tv/pic/cover/x.jpg?token=secret",
                    "file:///pic/cover/x.jpg", "https://lain.bgm.tv/img/no_icon_subject.png"]:
            with self.subTest(url=url):
                self.assertIsNone(auth.thumbnail_url({"images": {"common": url}}))
        self.assertEqual(auth.thumbnail_url({"images": {"common": URL.replace("https:", "")}}), URL)

    def test_only_api_get_receives_token(self):
        client = auth.ApiClient("test-secret-token", delay=0)
        requests = []

        def receive(request, timeout):
            requests.append(request)
            return BytesIO(b'{"username":"seiran"}')

        with patch.object(client._opener, "open", side_effect=receive):
            client.get("/v0/me")
            client.get("/v0/users/seiran/collections?subject_type=1&type=2&limit=50&offset=50")
            for path in ["https://example.com/v0/me", "//example.com/v0/me", "/v0/me?token=1", "/v0/subjects/1/../me",
                         "/v0/users/seiran/collections?subject_type=1&type=1&limit=50&offset=0",
                         "/v0/users/seiran/collections?subject_type=1&type=2&limit=50&offset=0&token=secret"]:
                with self.assertRaises(ValueError):
                    client.get(path)
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0].full_url, "https://api.bgm.tv/v0/me")
        for request in requests:
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer test-secret-token")

    def test_authenticated_redirect_is_refused_before_following(self):
        client = auth.ApiClient("test-secret-token", delay=0)
        request = Request("https://api.bgm.tv/v0/me", headers={"Authorization": "Bearer test-secret-token"})
        handler = next(handler for handler in client._opener.handlers if isinstance(handler, auth.NoRedirect))
        for target in ["https://example.com/token", "https://lain.bgm.tv/image.jpg", "http://api.bgm.tv/v0/me"]:
            with self.subTest(target=target), self.assertRaisesRegex(RuntimeError, "没有向跳转地址发送"):
                handler.http_error_302(request, BytesIO(), 302, "Found", {"location": target})

    def test_api_errors_do_not_echo_tokens_or_response_bodies(self):
        client = auth.ApiClient("test-secret-token", delay=0)
        errors = [HTTPError("https://api.bgm.tv/v0/me", 401, "test-secret-token", {}, BytesIO(b"private body")),
                  URLError("test-secret-token")]
        for error in errors:
            with self.subTest(error=type(error).__name__), patch.object(client._opener, "open", side_effect=error), patch.object(auth.time, "sleep"), redirect_stdout(StringIO()):
                with self.assertRaises(RuntimeError) as caught:
                    client.get("/v0/me")
                self.assertNotIn("test-secret-token", str(caught.exception))
                self.assertNotIn("private body", str(caught.exception))

    def test_bad_token_and_no_echo_terminal_are_rejected(self):
        for token in ["", "a\nb", "Bearer secret", "中文"]:
            with self.subTest(token=token), self.assertRaises(ValueError):
                auth.validate_token(token)
        with (patch.dict("os.environ", {}, clear=True),
              patch.object(auth.getpass, "getpass", side_effect=auth.getpass.GetPassWarning)):
            with self.assertRaisesRegex(RuntimeError, "系统 Terminal"):
                auth.read_token()


if __name__ == "__main__":
    unittest.main()
