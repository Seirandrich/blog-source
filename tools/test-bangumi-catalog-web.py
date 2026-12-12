from copy import deepcopy
import unittest

from bangumi_catalog_web import parse_catalog_html


INFO = {"id": 51838, "title": "年度目录", "total": 3, "updated_at": "2023-12-31T12:34:56+08:00"}
SUBJECTS = [{"id": 56706, "name": "作品", "type": 4, "comment": "API 作品评语"}]
# Structure verified against the live subject and character catalog pages.
HTML = '''<h1>年度目录</h1><div id="columnSubjectBrowserA">
<div class="grp_box"><a href="/user/seiran">作者</a>更新 <span>2023-12-31 12:34</span></div>
<div id="indexCatBox"><a href="/index/51838">全部 <small>3</small></a></div>
<ul id="browserItemList"><li id="item_56706"><h3><a href="/subject/56706">作品</a></h3></li></ul>
<h2>角色</h2><div class="browserCrtList"><div id="item_character56706"><h3><a href="/character/56706">同号角色</a></h3>
<div class="comment-box"><div class="text">目录角色评语<br>第二行 &amp; 内容</div><a>修改评价</a></div></div></div>
<h2>人物</h2><div id="item_person56706"><h3><a href="/person/56706">同号人物</a></h3></div>
</div><aside><a href="/character/999">不能当目录项目的侧栏链接</a></aside>'''


class CatalogWebTests(unittest.TestCase):
    def test_mixed_namespaces_order_and_comments(self):
        rows = parse_catalog_html(HTML, INFO, SUBJECTS, "seiran")
        self.assertEqual([(r["kind"], r["id"]) for r in rows], [(kind, 56706) for kind in ["subject", "character", "person"]])
        self.assertEqual(rows[0]["comment"], "API 作品评语")
        self.assertEqual(rows[1]["comment"], "目录角色评语\n第二行 & 内容")
        self.assertEqual(rows[2]["comment"], "")

    def test_login_wrong_catalog_owner_stale_time_and_missing_rows_fail(self):
        for page in ["<h1>请登录</h1>", HTML.replace('/user/seiran', '/user/other'), HTML.replace('/index/51838', '/index/123'),
                     HTML.replace('2023-12-31 12:34', '2023-12-30 12:34'), HTML.replace('item_person56706', 'unparsed_row')]:
            with self.subTest(page=page[:50]), self.assertRaises(ValueError):
                parse_catalog_html(page, INFO, SUBJECTS, "seiran")

    def test_missing_api_subject_is_not_silently_dropped(self):
        records = deepcopy(SUBJECTS)
        records[0]["id"] = 12345
        with self.assertRaises(ValueError):
            parse_catalog_html(HTML, INFO, records, "seiran")


if __name__ == "__main__":
    unittest.main()
