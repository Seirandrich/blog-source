"""Offline checks for one-time public log extraction; no credentials or network."""
import tempfile
import unittest
from pathlib import Path

import bangumi_blogs as blogs


def listing(keys, next_page=""):
    return ('<div id="headerProfile"><a href="/user/seiran">作者</a></div><div id="entry_list">'
            + ''.join(f'<h2 class="title"><a href="/blog/{key}">标题 {key}</a></h2>' for key in keys)
            + '</div>' + (f'<a href="/user/seiran/blog?page={next_page}">下一页</a>' if next_page else ''))


def article(key, author="seiran"):
    return f'''<div id="viewEntry"><div class="author"><a href="/user/{author}">作者</a></div>
<div class="header"><h1>标题 {key}</h1><div class="time">2024-2-29 23:04 · 2 分钟阅读</div>
<div class="tags"><a>游戏</a></div></div><div id="entry_content">第一段<br><br>第二段 <b>强调</b></div></div>
<div class="entry-related-subjects"><a href="/subject/123">作品</a></div>
<div id="comment_list"><p>其他人的回复</p></div>'''


class BlogsTest(unittest.TestCase):
    def test_author_approved_placeholder_skips_only_selected_host_and_blog(self):
        class Fake:
            def get(self, url, limit):
                if url.endswith('/blog/12'):
                    return article(12).replace('第二段', '<img src="https://p.sda1.dev/photo.jpg">第二段').encode()
                raise AssertionError('不得请求作者指定占位的原图')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'config').mkdir()
            (root / 'placeholder.jpg').write_bytes(b'\xff\xd8\xffplaceholder\xff\xd9')
            blogs.write_json(root / 'config/bangumi-blog-migration.json', {'placeholder_images': [
                {'blog_id': 12, 'host': 'p.sda1.dev', 'file': 'placeholder.jpg', 'alt': '小珂', 'reason': '作者要求'}]})
            report = blogs.fetch_blogs(root, keys=[12], fetcher=Fake())
            self.assertTrue(report['complete'])
            record = blogs.bangumi.read_json(root / '.work/bangumi-blogs/12/article.json')
            self.assertEqual(record['assets'][0]['replacement']['alt'], '小珂')

    def test_author_body_date_and_relationships(self):
        record = blogs.parse_blog(article(12), 12, 'seiran')
        self.assertEqual(record['date'], '2024-02-29T23:04:00+08:00')
        self.assertEqual(record['subjects'], [{'id': 123, 'name': '作品'}])
        self.assertEqual(record['tags'], ['游戏'])
        self.assertIn('<b>强调</b>', record['body_html'])
        self.assertNotIn('其他人的回复', record['body_html'])
        with self.assertRaisesRegex(ValueError, '作者'):
            blogs.parse_blog(article(12, 'other'), 12, 'seiran')
        with self.assertRaises(ValueError):
            blogs.parse_blog('<h1>登录</h1>', 12, 'seiran')

    def test_pagination_and_bad_responses(self):
        self.assertEqual(blogs.parse_list(listing([1, 2], 2), 'seiran', 1)['last_page'], 2)
        with self.assertRaises(ValueError):
            blogs.parse_list(listing([1, 1]), 'seiran', 1)
        with self.assertRaises(ValueError):
            blogs.parse_list('<p>限流</p>', 'seiran', 1)

    def test_fetch_all_and_resume(self):
        class Fake:
            calls = []
            def get(self, url, limit):
                self.calls.append(url)
                if url.endswith('/blog'):
                    return listing([12], 2).encode()
                if url.endswith('?page=2'):
                    return listing([13]).encode()
                return article(int(url.rsplit('/', 1)[1])).encode()
        fetcher = Fake()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report = blogs.fetch_blogs(root, fetcher=fetcher)
            self.assertTrue(report['complete'])
            self.assertEqual(report['discovered_ids'], [12, 13])
            fetcher.calls.clear()
            blogs.fetch_blogs(root, resume=True, fetcher=fetcher)
            self.assertTrue(all('/blog/' not in url for url in fetcher.calls))
            self.assertFalse((root / 'content').exists())

    def test_image_failure_not_success(self):
        class Fake:
            def get(self, url, limit):
                if url.endswith('/blog/12'):
                    return article(12).replace('第二段', '<img src="//lain.bgm.tv/fail.jpg">第二段').encode()
                raise RuntimeError('HTTP 502')
        with tempfile.TemporaryDirectory() as temp:
            report = blogs.fetch_blogs(Path(temp), keys=[12], fetcher=Fake())
            self.assertFalse(report['complete'])
            self.assertEqual(report['articles'], [])
            self.assertEqual(report['failures'][0]['id'], 12)


if __name__ == '__main__':
    unittest.main()
