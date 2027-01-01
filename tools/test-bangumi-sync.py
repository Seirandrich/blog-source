"""Offline regressions for pagination, interruption and missing R18 thumbnails."""

from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from io import BytesIO, StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import bangumi
import bangumi_sync as sync


URL = "https://bangumi.tv/book/list/seiran/collect"
IMAGE_URL = "https://lain.bgm.tv/r/400/pic/cover/l/00/00/111_sample.jpg"
HTML = (bangumi.ROOT / "tools/fixtures/bangumi/collection-page.html").read_text()
IMAGE = (bangumi.ROOT / "data/bangumi/thumbnails/56706.jpg").read_bytes()


class FakeFetcher:
    def __init__(self, responses):
        self.responses, self.calls = responses, []

    def get(self, url, limit):
        self.calls.append(url)
        response = self.responses[url]
        if isinstance(response, Exception):
            raise response
        return response.encode() if isinstance(response, str) else response


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="bangumi-sync-test-")
        self.root = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)

    def run_sync(self, fetcher, fresh=False):
        def fixture_snapshot(*args):
            return (*sync.read_collection_pages(*args), {})

        with redirect_stdout(StringIO()):
            return sync.synchronize("seiran", ["book"], self.root / "work", self.root / "data",
                                    self.root / "reports", fetcher, fresh,
                                    snapshot_loader=fixture_snapshot, method="public_collection_html")

    def test_parse_fields_and_no_thumbnail_placeholder(self):
        page = sync.parse_page(HTML, URL, "seiran", "book")
        self.assertEqual(page["total"], 2)
        first, second = page["records"]
        self.assertEqual(first["subject"]["name_cn"], "测试书 & Ω")
        self.assertEqual(first["collection"]["comment"], '第一行 & "引号"\n第二行 https://example.com/ 🎮')
        self.assertEqual(first["collection"]["rating"], 8)
        self.assertEqual(first["collection"]["date"], "2026-01-09")
        self.assertEqual(first["collection"]["tags"], ["中文", "PC", "2024"])
        self.assertIsNone(second["collection"]["rating"])
        self.assertEqual(second["collection"]["comment"], "")
        self.assertIsNone(second["subject"]["cover"]["source_url"])
        self.assertEqual(page["unavailable_images"]["222"]["reason"], "website_placeholder")

    def test_login_or_foreign_user_is_not_an_empty_collection(self):
        for html in ["<html>请登录</html>", HTML.replace('/user/seiran', '/user/other')]:
            with self.subTest(html=html[:30]), self.assertRaises(ValueError):
                sync.parse_page(html, URL, "seiran", "book")

    def test_empty_category_is_valid_only_with_zero_count(self):
        html = '<div id="headerProfile"><a href="/user/seiran">me</a><a class="focus" href="/book/list/seiran/collect">读过 (0)</a></div>'
        self.assertEqual(sync.parse_page(html, URL, "seiran", "book")["records"], [])
        with self.assertRaises(ValueError):
            sync.parse_page(html.replace('(0)', '(1)'), URL, "seiran", "book")

    def test_follow_next_page_and_check_all_ids(self):
        page1 = HTML.replace('读过 (2)', '读过 (4)').replace('</body>', '<a class="p" href="/book/list/seiran/collect?page=2">››</a></body>')
        page2 = HTML.replace('读过 (2)', '读过 (4)').replace('111', '333').replace('222', '444')
        fetcher = FakeFetcher({URL: page1, URL + '?page=2': page2})
        with redirect_stdout(StringIO()):
            records, missing, counts, pages = sync.read_collection_pages('seiran', ['book'], self.root, fetcher)
        self.assertEqual(set(records), {111, 222, 333, 444})
        self.assertEqual(counts['book'], {'expected': 4, 'collected': 4})
        self.assertEqual(len(pages), 2)

    def test_failed_next_page_resumes_without_refetching_saved_pages(self):
        page1 = HTML.replace('读过 (2)', '读过 (4)').replace('</body>', '<a class="p" href="/book/list/seiran/collect?page=2">››</a></body>')
        page2 = HTML.replace('读过 (2)', '读过 (4)').replace('111', '333').replace('222', '444')
        failed = FakeFetcher({URL: page1, URL + '?page=2': RuntimeError('HTTP 502')})
        with redirect_stdout(StringIO()), self.assertRaisesRegex(RuntimeError, r'book 第 2 页.*HTTP 502'):
            sync.read_collection_pages('seiran', ['book'], self.root, failed)
        cache = self.root / 'pages/book-1.json'
        content, mtime = cache.read_bytes(), cache.stat().st_mtime_ns
        resumed = FakeFetcher({URL: page1, URL + '?page=2': page2})
        output = StringIO()
        with redirect_stdout(output):
            records, _, counts, _ = sync.read_collection_pages('seiran', ['book'], self.root, resumed)
        self.assertEqual(resumed.calls, [URL + '?page=2', URL])  # Missing page, then one live consistency check.
        self.assertEqual(set(records), {111, 222, 333, 444})
        self.assertEqual(counts['book']['collected'], 4)
        self.assertEqual(cache.read_bytes(), content)
        self.assertEqual(cache.stat().st_mtime_ns, mtime)
        self.assertIn('（读取缓存）', output.getvalue())

    def test_repeated_page_and_missing_page_block_metadata_commit(self):
        page1 = HTML.replace('读过 (2)', '读过 (4)').replace('</body>', '<a class="p" href="/book/list/seiran/collect?page=2">››</a></body>')
        for second in [RuntimeError('network interrupted'), HTML.replace('读过 (2)', '读过 (4)')]:
            with self.subTest(second=str(second)[:30]):
                fetcher = FakeFetcher({URL: page1, URL + '?page=2': second})
                with self.assertRaises((ValueError, RuntimeError)):
                    self.run_sync(fetcher, fresh=True)
                self.assertFalse((self.root / 'data').exists())

    def test_missing_images_preserve_metadata_and_can_resume(self):
        report = self.run_sync(FakeFetcher({URL: HTML, IMAGE_URL: RuntimeError('HTTP 403')}))
        self.assertTrue(report['metadata_complete'])
        self.assertFalse(report['media_complete'])
        self.assertEqual(len(bangumi.read_records(self.root / 'data')), 2)
        unchanged = self.root / 'data/222.json'
        previous_mtime = unchanged.stat().st_mtime_ns
        fetcher = FakeFetcher({URL: HTML, IMAGE_URL: IMAGE})
        report = self.run_sync(fetcher)
        self.assertEqual(fetcher.calls.count(URL), 1)  # Cached page + live completeness check.
        self.assertEqual(report['pending_thumbnails'], 1)
        self.assertEqual(unchanged.stat().st_mtime_ns, previous_mtime)
        self.assertTrue((self.root / 'data/thumbnails/111.jpg').is_file())
        pending = json.loads((self.root / 'reports/pending-thumbnails.json').read_text())
        self.assertEqual(pending['items'][0]['subject_id'], 222)
        self.assertTrue(pending['items'][0]['r18_tag_hint'])
        self.assertEqual(pending['items'][0]['reason'], 'website_placeholder')
        self.assertNotIn('https://bangumi.tv/img/no_icon_subject.png', fetcher.calls)
        again = self.run_sync(FakeFetcher({URL: HTML}))
        self.assertEqual(again['reused_thumbnails'], 1)
        self.assertFalse(list(self.root.rglob('*.part')))

    def test_bad_or_oversized_image_is_not_committed_as_thumbnail(self):
        for content in [b'<html>login</html>', b'\xff\xd8\xff' + b'x' * 3_000_001 + b'\xff\xd9']:
            with self.subTest(length=len(content)):
                report = self.run_sync(FakeFetcher({URL: HTML, IMAGE_URL: content}))
                self.assertEqual(report['pending_thumbnails'], 2)
                record = json.loads((self.root / 'data/111.json').read_text())
                self.assertIsNone(record['subject']['cover']['local_path'])


class RequestRetryTests(unittest.TestCase):
    def response(self):
        response = BytesIO(b'valid response')
        response.url = URL
        return response

    def http_error(self, code, retry_after=''):
        return HTTPError(URL, code, 'upstream error', {'Retry-After': retry_after}, BytesIO())

    def test_three_temporary_failures_can_recover_on_fourth_request(self):
        output = StringIO()
        errors = [self.http_error(502) for _ in range(3)]
        with patch.object(sync, 'urlopen', side_effect=errors + [self.response()]) as request, patch.object(sync.time, 'sleep') as sleep, redirect_stdout(output):
            self.assertEqual(sync.Fetcher(delay=0).get(URL, 100), b'valid response')
        self.assertEqual(request.call_count, 4)
        self.assertEqual([call.args[0] for call in sleep.call_args_list if call.args[0] > 0], [5, 10, 20])
        self.assertIn('第 4/5 次请求', output.getvalue())
        self.assertTrue(all(error.fp.closed for error in errors))

    def test_exhausted_errors_are_bounded_and_permission_errors_not_retried(self):
        for code, attempts in [(502, 5), (403, 1), (404, 1)]:
            with self.subTest(code=code), patch.object(sync, 'urlopen', side_effect=[self.http_error(code) for _ in range(attempts)]) as request, patch.object(sync.time, 'sleep'), redirect_stdout(StringIO()):
                with self.assertRaisesRegex(RuntimeError, f'HTTP {code}（已尝试 {attempts} 次）'):
                    sync.Fetcher(delay=0).get(URL, 100)
                self.assertEqual(request.call_count, attempts)

    def test_server_retry_after_is_respected(self):
        with patch.object(sync, 'urlopen', side_effect=[self.http_error(429, '45'), self.response()]), patch.object(sync.time, 'sleep') as sleep, redirect_stdout(StringIO()):
            self.assertEqual(sync.Fetcher(delay=0).get(URL, 100), b'valid response')
        self.assertIn(45, [call.args[0] for call in sleep.call_args_list])

    def test_long_retry_after_stops_instead_of_retrying_too_soon(self):
        with patch.object(sync, 'urlopen', side_effect=self.http_error(429, '120')) as request, patch.object(sync.time, 'sleep') as sleep:
            with self.assertRaisesRegex(RuntimeError, '服务器要求等待 120 秒'):
                sync.Fetcher(delay=0).get(URL, 100)
        self.assertEqual(request.call_count, 1)
        self.assertFalse(any(call.args[0] > 0 for call in sleep.call_args_list))

    def test_http_date_retry_after_and_invalid_header(self):
        fixed = datetime(2026, 12, 12, 12, 30, tzinfo=timezone.utc)
        with patch.object(sync, 'datetime') as clock, patch.object(sync.time, 'sleep') as sleep, redirect_stdout(StringIO()):
            clock.now.return_value = fixed
            sync.wait_before_retry(0, 'HTTP 503', format_datetime(fixed + timedelta(seconds=40), usegmt=True))
            sleep.assert_called_with(40)
            sync.wait_before_retry(0, 'HTTP 503', 'invalid Retry-After')
            sleep.assert_called_with(5)


if __name__ == '__main__':
    unittest.main()
