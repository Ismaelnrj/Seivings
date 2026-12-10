// node web/text.test.mjs : the icon glyph rule, same cases as tests/test_icon_glyphs.py
import assert from "node:assert/strict";
import { dropIconGlyphs } from "./text.js";

const L = (t) => ({ text: t, score: 0.95, box: [[0, 0], [1, 0], [1, 1], [0, 1]] });
const texts = (ls) => ls.map((l) => l.text);
const LATIN = ["cursor / plugins", "Code Issues 162", "Files main", "plugins / pstack /", "mattpocock / skills"];

assert.deepEqual(texts(dropIconGlyphs([...LATIN.map(L), L("凸")])), LATIN);
const cjk = ["设置", "通知", "是", "隐私与安全", "は", "로그인"];
assert.deepEqual(texts(dropIconGlyphs(cjk.map(L))), cjk);
const mixed = [...LATIN, "日本", "Tokyo 東京 office"];
assert.deepEqual(texts(dropIconGlyphs([...mixed.map(L), L("凸")])), [...mixed, "凸"]);
assert.deepEqual(texts(dropIconGlyphs([L("OK"), L("凸")])), ["OK", "凸"]);
assert.deepEqual(texts(dropIconGlyphs([...LATIN.map(L), L("A"), L("x")])), [...LATIN, "A", "x"]);
console.log("text.test.mjs: 5 passed");
