// Turn OCR lines into Seivings text and a verdict, as the Python package
// does for its local engine (ocr._reading_order, ocr.to_text,
// core._normalize, core._verdict, core._sideways, tokens.py).

const MIN_CONFIDENCE = 70;
const MAX_SIDEWAYS = 0.5;
// Share of text free graphics above which the words alone lose real
// information (measured in Python: text only screenshots 0.03 or less,
// dashboards and charts 0.18 or more).
const MAX_GRAPHICS = 0.08;
const PATCH = 28;
const HIGH_TIER = { edge: 2576, tokens: 4784 }; // Claude 4.7 and later
const CHARS_PER_TOKEN = 3.5; // deliberately low: savings are a floor

const median = (xs) => {
  const s = [...xs].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

// Python's round(): exact halves go to the even neighbor, as the API does.
const roundHalfEven = (v) => {
  const f = Math.floor(v), d = v - f;
  if (d > 0.5) return f + 1;
  if (d < 0.5) return f;
  return f % 2 === 0 ? f : f + 1;
};

function fits(w, h, t) {
  return Math.ceil(w / PATCH) * PATCH <= t.edge && Math.ceil(h / PATCH) * PATCH <= t.edge &&
    Math.ceil(w / PATCH) * Math.ceil(h / PATCH) <= t.tokens;
}

export function resizedSize(w, h, t = HIGH_TIER) {
  if (fits(w, h, t)) return [w, h];
  if (h > w) {
    const [rh, rw] = resizedSize(h, w, t);
    return [rw, rh];
  }
  const aspect = w / h;
  let lo = 1, hi = w;
  while (lo + 1 < hi) {
    const mid = (lo + hi) >> 1;
    if (fits(mid, Math.max(roundHalfEven(mid / aspect), 1), t)) lo = mid;
    else hi = mid;
  }
  return [lo, Math.max(roundHalfEven(lo / aspect), 1)];
}

/** Visual tokens Claude bills for an image of this size. */
export function imageTokens(w, h) {
  const [rw, rh] = resizedSize(w, h);
  return Math.ceil(rw / PATCH) * Math.ceil(rh / PATCH);
}

export const textTokens = (text) => (text ? Math.ceil([...text].length / CHARS_PER_TOKEN) : 0);

/** Order lines the way a person reads the screen: recursive XY cut, with
 * table rows read across. Returns blocks of lines; a block is one part of
 * the screen (a sidebar, a column, a card, a paragraph). */
export function readingOrder(lines) {
  if (!lines.length) return [];
  const items = lines.map((l) => ({ ...l, words: l.text.split(/\s+/).length }));
  const lineH = median(items.map((b) => b.box[3] - b.box[1]));
  const cy = (b) => (b.box[1] + b.box[3]) / 2;

  const aligned = (a, c) => {
    const centers = c.map(cy);
    const hits = a.filter((y) => centers.some((v) => Math.abs(cy(y) - v) < 0.3 * lineH)).length;
    return hits / Math.max(1, a.length);
  };
  const short = (part) => median(part.map((x) => x.words)) <= 4;
  const isTable = (a, c) => aligned(a, c) > 0.6 && aligned(c, a) > 0.6 && short(a) && short(c);

  const rows = (part) => {
    const out = [];
    let row = [];
    for (const b of [...part].sort((p, q) => cy(p) - cy(q))) {
      if (row.length && cy(b) - cy(row[0]) > 0.5 * lineH) {
        out.push(...row.sort((p, q) => p.box[0] - q.box[0]));
        row = [];
      }
      row.push(b);
    }
    return out.concat(row.sort((p, q) => p.box[0] - q.box[0]));
  };

  const cut = (part, depth = 0) => {
    if (part.length <= 1 || depth > 24) return [rows(part)];
    for (const axis of [0, 1]) { // 0: columns (x gaps), 1: paragraphs (y gaps)
      const lo = axis === 0 ? 0 : 1, hi = axis === 0 ? 2 : 3;
      const minGap = 0.8 * lineH; // a gutter about one line wide separates columns
      const spans = [...part].sort((p, q) => p.box[lo] - q.box[lo]);
      let reach = spans[0].box[hi];
      for (const b of spans.slice(1)) {
        if (b.box[lo] - reach > minGap) {
          const first = part.filter((x) => x.box[lo] < b.box[lo]);
          const second = part.filter((x) => x.box[lo] >= b.box[lo]);
          if (axis === 0 && isTable(first, second)) break;
          return cut(first, depth + 1).concat(cut(second, depth + 1));
        }
        reach = Math.max(reach, b.box[hi]);
      }
    }
    return [rows(part)];
  };
  return cut(items);
}

/** One output line per OCR line, a blank line between blocks, spacing tidied. */
export function toText(blocks) {
  const text = blocks.map((b) => b.map((l) => l.text).join("\n")).join("\n\n");
  return text
    .split("\n")
    .map((ln) => ln.replace(/\s+$/, "").replace(/[ \t]{2,}/g, " "))
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .replace(/^\n+|\n+$/g, "");
}

/** Mean line confidence (0 to 100), weighted by length, as Python weights words. */
export function confidence(lines) {
  let total = 0, sum = 0;
  for (const l of lines) {
    const n = [...l.text.replace(/\s+/g, "")].length;
    total += n;
    sum += l.score * 100 * n;
  }
  return total ? sum / total : 0;
}

/** Text running vertically, as on a page turned 90 degrees: OCR then reads
 * confident nonsense, so it must not pass. */
export function sideways(lines) {
  const long = lines.filter((l) => [...l.text].length >= 3);
  if (long.length < 5) return false;
  const tall = long.filter((l) => l.box[3] - l.box[1] > l.box[2] - l.box[0]).length;
  return tall / long.length > MAX_SIDEWAYS;
}

/** Everything the page shows for one image. */
// Han, kana and Hangul. A screenshot's icons (a copy button, a share arrow)
// are sometimes read as one of these characters.
const CJK = /[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff]/;
const LATIN = /[A-Za-z\u00c0-\u024f]/g;

// Drops a line that is a single CJK character on a page with no other CJK
// text and plenty of Latin text: almost surely an icon misread, not writing.
// Same rule as the Python engine (ocr._drop_icon_glyphs).
export function dropIconGlyphs(lines) {
  const lone = (l) => { const t = l.text.trim(); return [...t].length === 1 && CJK.test(t); };
  const rest = lines.filter((l) => !lone(l)).map((l) => l.text).join("");
  if (CJK.test(rest) || (rest.match(LATIN) || []).length < 20) return lines;
  return lines.filter((l) => !lone(l));
}

export function convert(ocrResult) {
  const { width, height, graphics = 0, controls = 0 } = ocrResult;
  const lines = dropIconGlyphs(ocrResult.lines);
  const text = toText(readingOrder(lines));
  const original = imageTokens(width, height);
  const tokens = textTokens(text);
  const conf = confidence(lines);
  const notes = [];
  let verdict;
  if (!text.trim()) {
    verdict = "keep_original";
    notes.push("No text found: the picture itself is the content. Send the image.");
  } else if (tokens >= original) {
    verdict = "keep_original";
    notes.push("The text is not cheaper than the image. Send the image.");
  } else {
    verdict = "use_text";
    if (conf < MIN_CONFIDENCE) {
      verdict = "review";
      notes.push("Low reading confidence: check the text against the image.");
    }
    if (graphics >= MAX_GRAPHICS) {
      verdict = "review";
      notes.push(`Charts, diagrams or pictures cover about ${Math.round(100 * graphics)}% of the image, and the text cannot carry them. Send the image if they matter.`);
    }
    if (controls > 0) {
      verdict = "review";
      notes.push(`It shows ${controls === 1 ? "a switch or checkbox" : "switches or checkboxes"}, and this version cannot read whether ${controls === 1 ? "it is" : "they are"} on. Send the image if that matters.`);
    }
    if (sideways(lines)) {
      verdict = "review";
      notes.push("The text looks turned sideways, so it was probably misread. Turn the image upright first.");
    }
  }
  return { text, verdict, notes, originalTokens: original, textTokens: tokens,
           savedPct: original ? (100 * (original - tokens)) / original : 0, confidence: conf, graphics, controls };
}
