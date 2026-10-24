import assert from 'node:assert/strict';
import * as lib from './library/node/index.js';
const api=lib.api ?? lib['wisp:python-strings/api@0.1.0'] ?? lib;
assert.match(api.runtimeInfo(), /platform=wasi/);
assert.equal(api.transform(JSON.stringify({text:'# Hello'})),'<h1>Hello</h1>');
assert.throws(()=>api.transform('not json'));
assert.throws(()=>api.transform('{"text":42}'));
for(let i=0;i<100;i++) {
 const text=`Hello **世界-${i}** 🦀`;
 assert.equal(api.transform(JSON.stringify({text})),`<p>Hello <strong>世界-${i}</strong> 🦀</p>`);
}
assert.equal(api.transform('{"text":"a\\nb","extensions":["nl2br"]}'),'<p>a<br />\nb</p>');
const extensionCases=[
 ['tables','| a | b |\n|---|---|\n| 1 | 2 |',/<table>/],
 ['fenced_code','```js\nx\n```',/<pre><code class="language-js">x/],
 ['sane_lists','1. a\n2. b',/<ol>/],
 ['smarty','"hello"',/&ldquo;hello&rdquo;/],
 ['md_in_html','<div markdown="1">\n**x**\n</div>',/<strong>x<\/strong>/],
 ['def_list','Term\n: definition',/<dl>/],
 ['abbr','*[HTML]: Hyper Text Markup Language\n\nHTML',/<abbr title=/],
 ['footnotes','word[^1]\n\n[^1]: note',/footnote/],
 ['attr_list','hello\n{: #sample}',/id="sample"/],
 ['toc','# Heading',/id="heading"/]
];
for(const [extension,text,pattern] of extensionCases) assert.match(api.transform(JSON.stringify({text,extensions:[extension]})),pattern);
console.log('Python-Markdown: package imports, string WIT, errors recover, Unicode, extension, 100 repeated calls passed');
