import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { test } from 'node:test';
import { markdownToHtml } from 'satteri';
import { createSatteriMarkdownProcessor } from '@astrojs/markdown-satteri';
import { fallbackImage, fallbackUrl, htmlImageAssets, imageFallbackPlugin, imageInventory, resolveContentImage, rewriteHtmlImages } from '../site/lib/image-fallback.mjs';
import { readBangumiItem } from '../site/lib/bangumi-references.mjs';
import { imageFallbackIntegration } from '../site/lib/image-fallback-integration.mjs';

async function fixture(t) {
  await fs.mkdir('.work', { recursive: true });
  const directory = await fs.mkdtemp(path.resolve('.work/image-fallback-'));
  t.after(() => fs.rm(directory, { recursive: true, force: true }));
  const file = path.join(directory, 'index.md');
  return { directory, file, fileURL: pathToFileURL(file) };
}

test('missing local, public and reference images become bundled fallback imports; links stay intact', async t => {
  const { fileURL } = await fixture(t);
  const processor = await createSatteriMarkdownProcessor({ syntaxHighlight: false, hastPlugins: [imageFallbackPlugin()] });
  const result = await processor.render('![正文](./missing.png)\n\n![引用][pic]\n\n[pic]: /absent.png\n\n[普通链接][pic]', { fileURL });
  assert.equal((result.code.match(/__ASTRO_IMAGE_/g) ?? []).length, 2);
  assert.match(result.code, /cute-carlotta-placeholder.jpg/);
  assert.match(result.code, /href="\/absent.png"/);
  assert.deepEqual(result.metadata.localImagePaths, ['../../media/shared/cute-carlotta-placeholder.jpg']);
});

test('raw HTML and picture candidates retain attributes and use a published fallback', async t => {
  const { directory, fileURL } = await fixture(t);
  const source = '<picture><source srcset="./a.webp 1x, ./b.webp 2x"><img src="./absent.png" alt="说明" class="example" width="123"></picture>';
  const { html } = markdownToHtml(source, { fileURL, hastPlugins: [imageFallbackPlugin()] });
  assert.equal((html.match(/\/_images\/cutecarlotta.jpg/g) ?? []).length, 3);
  assert.match(html, /alt="说明"/);
  assert.match(html, /class="example"/);
  assert.match(html, /width="123"/);
  assert.match(html, /<picture><source/);
  assert.equal(rewriteHtmlImages('<a href="./missing.png">link</a>', () => fallbackUrl), '<a href="./missing.png">link</a>');
  const existing = path.join(directory, '原图 with spaces.jpg');
  await fs.copyFile(fallbackImage, existing);
  const preserved = markdownToHtml('<img src="./原图%20with%20spaces.jpg" alt="原图">', { fileURL, hastPlugins: [imageFallbackPlugin()] });
  const url = /src="([^"]+)"/.exec(preserved.html)[1];
  assert.notEqual(url, fallbackUrl);
  assert.equal(htmlImageAssets.get(url), existing);
});

test('restored, removed and case-mismatched images change the result and content inventory', async t => {
  const { directory, file, fileURL } = await fixture(t);
  const image = path.join(directory, 'photo.png');
  const before = imageInventory(directory);
  assert.equal(resolveContentImage('./photo.png', file).missing, true);
  await fs.mkdir(path.join(directory, 'content'));
  await fs.copyFile(fallbackImage, image);
  await fs.copyFile(fallbackImage, path.join(directory, 'content/photo.jpg'));
  assert.notDeepEqual(imageInventory(directory), before);
  const present = imageInventory(directory);
  await fs.appendFile(path.join(directory, 'content/photo.jpg'), 'changed');
  assert.notDeepEqual(imageInventory(directory), present, 'replacing an image without renaming it invalidates rendered HTML URLs');
  assert.equal(resolveContentImage('./photo.png', file).missing, false);
  assert.equal(resolveContentImage('./Photo.png', file).missing, true);
  const restored = markdownToHtml('![原图](./photo.png)', { fileURL, hastPlugins: [imageFallbackPlugin()] });
  assert.match(restored.html, /src="\.\/photo.png"/);
  await fs.unlink(image);
  const removed = markdownToHtml('![原图](./photo.png)', { fileURL, hastPlugins: [imageFallbackPlugin()] });
  assert.match(removed.html, /cute-carlotta-placeholder.jpg/);
});

test('missing Bangumi collection, subject, character and person thumbnails use the same image without editing JSON', async t => {
  const { directory } = await fixture(t);
  const collection = JSON.parse(await fs.readFile('data/bangumi/56706.json', 'utf8'));
  const file = path.join(directory, '56706.json');
  await fs.writeFile(file, JSON.stringify(collection));
  assert.equal(readBangumiItem(56706, directory).image, fallbackImage);
  assert.deepEqual(JSON.parse(await fs.readFile(file, 'utf8')), collection);
  for (const kind of ['subject', 'character', 'person']) {
    await fs.mkdir(path.join(directory, kind + 's'));
    const record = { schema_version: 1, entity_type: kind, entity_id: 1,
      name: '名称', name_cn: '', info: '', cover: { local_path: `../thumbnails/${kind}-1.jpg` },
      ...(kind === 'subject' ? { subject_type: 'book' } : {}) };
    await fs.writeFile(path.join(directory, kind + 's/1.json'), JSON.stringify(record));
    assert.equal(readBangumiItem(kind === 'subject' ? 1 : `${kind}:1`, directory).image, fallbackImage);
  }
});

test('build, dev and preview startup report missing source images; static output has real fallback files', async t => {
  for (const command of ['build', 'dev', 'preview']) {
    const { directory } = await fixture(t);
    const post = path.join(directory, 'content/posts/example');
    await fs.mkdir(post, { recursive: true });
    await fs.writeFile(path.join(post, 'index.md'), '---\nslug: example\ncover: ./missing-cover.jpg\n---\n![正文](./missing.png)');
    const warnings = [];
    const originalWarn = console.warn;
    const integration = imageFallbackIntegration();
    try {
      console.warn = text => warnings.push(text);
      await integration.hooks['astro:config:setup']({ command, config: { root: pathToFileURL(directory + '/') }, updateConfig() {} });
    } finally { console.warn = originalWarn; }
    assert.equal(warnings.length, 2, command);
    assert.ok(warnings.every(text => /图片提示.*cutecarlotta/.test(text)), command);
    if (command !== 'build') continue;
    const output = path.join(directory, 'dist');
    await fs.mkdir(output);
    await fs.copyFile(fallbackImage, path.join(output, 'valid.jpg'));
    await fs.writeFile(path.join(output, 'index.html'), '<img src="/absent.jpg" alt="缺图"><img src="/valid.jpg" alt="原图"><a href="/absent.jpg">附件</a>');
    await fs.writeFile(path.join(output, 'style.css'), 'a{background:url("/absent.png")}b{background:url("/valid.jpg")}');
    await integration.hooks['astro:build:done']({ dir: pathToFileURL(output + '/') });
    const result = await fs.readFile(path.join(output, 'index.html'), 'utf8');
    assert.match(result, /src="\/_images\/cutecarlotta.jpg"/);
    assert.match(result, /src="\/valid.jpg"/);
    assert.match(result, /href="\/absent.jpg"/);
    assert.match(await fs.readFile(path.join(output, 'style.css'), 'utf8'), /url\("\/_images\/cutecarlotta.jpg"\)/);
    assert.deepEqual(await fs.readFile(path.join(output, fallbackUrl)), await fs.readFile(fallbackImage));
  }
});
