import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { optimize } from 'svgo';

// Test the parser actually resolved by SVGO, including its CommonJS consumer.
const requireFromSvgo = createRequire(import.meta.resolve('svgo'));
const parserPath = requireFromSvgo.resolve('css-what');
const { parse, stringify } = await import(pathToFileURL(parserPath).href);
assert.equal(requireFromSvgo('css-what/package.json').version, '8.1.0');
assert.equal(typeof requireFromSvgo('css-select').selectAll, 'function');

// Regression coverage for the three advisories fixed by css-what 8.1.0.
assert.throws(() => parse('.scope }body{color:red}x'));
const escaped = parse('.scope\\{\\} body');
const serialized = stringify(escaped);
assert.deepEqual(parse(serialized), escaped);
assert.notEqual(serialized, '.scope{} body');

const nested = ':not('.repeat(10000) + 'a' + ')'.repeat(10000);
assert.equal(stringify(parse(nested)), nested);

// Real SVG optimization exercises both class and child selector matching.
const input = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 20"><style>.paint{fill:#ff0000}.group > circle{stroke:#0000ff;stroke-width:2}</style><rect class="paint" x="0" y="0" width="10" height="10"/><g class="group"><circle cx="25" cy="10" r="5"/></g></svg>';
const { data } = optimize(input, { multipass: true });
assert.match(data, /viewBox="0 0 40 20"/);
assert.match(data, /fill:red/);
assert.match(data, /stroke:#00f/);
assert.match(data, /<circle\b/);
assert.doesNotMatch(data, /<style\b/);

console.log('SVG 样式优化、模块兼容、CSS 转义和深层选择器回归检查：通过');
