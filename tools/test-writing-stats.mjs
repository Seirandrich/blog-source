import test from 'node:test';
import assert from 'node:assert/strict';
import { countChineseAndEnglish, countMarkdownWriting, writingStats } from '../site/lib/writing-stats.mjs';

test('counts Han characters and whole English words, ignoring numbers, symbols and other scripts', () => {
  assert.deepEqual(countChineseAndEnglish('中文𠮷繁體 English中文 don’t well-written 123 3D snake_case café cafe\u0301 русский かな 한글 😀！'),
    { chinese: 7, english: 3, total: 10 });
  assert.deepEqual(countChineseAndEnglish('... 123 かな 😀'), { chinese: 0, english: 0, total: 0 });
  assert.equal(countChineseAndEnglish('中文 https://example.com/path?word=yes。 hello@example.com 英文').total, 4);
});

test('counts authored Markdown text and footnotes without markup, code, images or generated cards', () => {
  const markdown = [
    '正文 **hello** [world](https://example.com/ignored) h**el**lo',
    '', '> 引用',
    '', '| word |', '| --- |', '| text |',
    '', '脚注[^note]', '', '[^note]: 注文 notes',
    '', '[[bangumi:129094]] [[bangumi:character:1]] [[bangumi:person:2]]',
    '', '![不统计的图片 words](image.png "ignored")',
    '', '`ignored code` $ignored$ <https://example.com/ignore>',
    '', '```js', '代码 ignored', '```',
    '', '$$', '数学 ignored', '$$',
    '', '<!-- 注释 ignored -->',
    '', '<script>忽略 script</script>',
    '', '<div title="ignored">可见 <em>visible</em></div>',
    '', '<div hidden>隐藏 ignored</div>',
    '', '<iframe src="https://example.com">ignored</iframe>',
    '', '<code>忽略 inline</code> <span hidden>隐藏 hidden</span> <span aria-hidden="true">隐藏 hidden</span>',
  ].join('\n');
  assert.deepEqual(countMarkdownWriting(markdown), { chinese: 10, english: 7, total: 17 });
  assert.equal(countMarkdownWriting('one\n\ntwo\n\n- three\n- four').english, 4);
});

test('counts published bodies and comments once, excludes drafts/fixtures, and recomputes after changes', () => {
  const posts = [
    { data: { title: '不统计的元信息 title', tags: ['ignore'] }, body: '正文 hello' },
    { data: { draft: true }, body: '未发布 draft' },
    { data: { unlisted: true }, body: '隐藏' },
    { data: {}, body: '样例', filePath: 'tools/fixtures/posts/sample/index.md' },
  ];
  const reviews = [{ data: { comment: '短评 world', title: 'ignored', tags: ['ignored'] } }, { data: { comment: '' } }];
  assert.deepEqual(writingStats(posts, reviews), { chinese: 6, english: 2, total: 8 });
  posts[0].body += ' added';
  posts[1].data.draft = false;
  reviews[0].data.comment = '更新';
  assert.deepEqual(writingStats(posts, reviews), { chinese: 9, english: 3, total: 12 });
  assert.deepEqual(writingStats([], []), { chinese: 0, english: 0, total: 0 });
});
