// In-browser OCR with the models Seivings uses in Python (RapidOCR's
// PP-OCRv6 small), run by onnxruntime-web. The steps mirror RapidOCR 3.10
// (rapidocr/main.py, ch_ppocr_det, ch_ppocr_rec) closely enough that word
// recall matched Python within 0.3% on 16 test screenshots.
//
// Everything runs on the device; the image is never uploaded.

const DET = { limit: 736, thresh: 0.3, boxThresh: 0.5, unclip: 1.6, minSize: 3 };
const REC = { h: 48, w: 320, batch: 6, textScore: 0.5 };
const BOUNDS = { min: 30, max: 2000 };

let det, rec, chars;

// The models are 31 MB: keep them in the browser's cache storage so a phone
// downloads them once, not on every visit.
async function fetchBytes(url, version) {
  let cache = null;
  if (/^https?:$/.test(location.protocol)) { // an extension's own files need no cache
    try {
      cache = await caches.open(`seivings-models-${version}`);
    } catch {
      // no cache storage (private browsing, some in-app browsers): download each time
    }
  }
  let res;
  try {
    res = cache ? await cache.match(url) : undefined;
  } catch {
    res = undefined;
  }
  if (!res) {
    res = await fetch(url);
    if (!res.ok) throw new Error(`could not download ${url} (${res.status})`);
    if (cache) {
      try {
        await cache.put(url, res.clone());
      } catch {
        // storage full: still works, just downloads again next time
      }
    }
  }
  return new Uint8Array(await res.arrayBuffer());
}

export async function load(base = ".", version = "dev") {
  // Threads need a cross origin isolated page (coi-serviceworker.js sets that up).
  ort.env.wasm.numThreads = globalThis.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 1) : 1;
  // An absolute URL: a relative one is resolved against ort's own folder.
  ort.env.wasm.wasmPaths = new URL(`${base}/ort/`, location.href).href;
  const opts = { executionProviders: ["wasm"], graphOptimizationLevel: "all" };
  const [detBytes, recBytes, dict] = await Promise.all([
    fetchBytes(`${base}/models/det.onnx`, version),
    fetchBytes(`${base}/models/rec.onnx`, version),
    fetch(`${base}/models/dict.json`).then((r) => r.json()),
  ]);
  det = await ort.InferenceSession.create(detBytes, opts);
  rec = await ort.InferenceSession.create(recBytes, opts);
  chars = ["blank", ...dict, " "];
  return { threads: ort.env.wasm.numThreads };
}

function canvas(w, h) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return c;
}

function resized(src, w, h) {
  const c = canvas(w, h);
  const g = c.getContext("2d");
  g.imageSmoothingEnabled = true;
  g.imageSmoothingQuality = "low"; // bilinear, like cv2.INTER_LINEAR
  g.drawImage(src, 0, 0, w, h);
  return c;
}

// RGB order: Seivings hands RapidOCR a PIL (RGB) array as is.
function toTensor(c, padW = c.width) {
  const { width: w, height: h } = c;
  const px = c.getContext("2d").getImageData(0, 0, w, h).data;
  const out = new Float32Array(3 * h * padW); // padding stays 0, as in RapidOCR
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      for (let ch = 0; ch < 3; ch++) out[ch * h * padW + y * padW + x] = (px[i + ch] / 255 - 0.5) / 0.5;
    }
  }
  return out;
}

const r32 = (v) => Math.round(v / 32) * 32;

function withinBounds(c) {
  let { width: w, height: h } = c;
  if (Math.max(w, h) > BOUNDS.max) {
    const ratio = BOUNDS.max / Math.max(w, h);
    c = resized(c, r32(Math.trunc(w * ratio)), r32(Math.trunc(h * ratio)));
  }
  ({ width: w, height: h } = c);
  if (Math.min(w, h) < BOUNDS.min) {
    const ratio = BOUNDS.min / Math.min(w, h);
    c = resized(c, r32(Math.trunc(w * ratio)), r32(Math.trunc(h * ratio)));
  }
  return c;
}

async function detect(c) {
  const { width: w, height: h } = c;
  const ratio = Math.min(w, h) < DET.limit ? DET.limit / Math.min(w, h) : 1;
  const rw = r32(Math.trunc(w * ratio));
  const rh = r32(Math.trunc(h * ratio));
  const input = new ort.Tensor("float32", toTensor(resized(c, rw, rh)), [1, 3, rh, rw]);
  const out = await det.run({ [det.inputNames[0]]: input });
  const pred = out[det.outputNames[0]].data; // 1 x 1 x rh x rw
  // Binarize, then dilate with a 2 x 2 kernel (cv2 anchors it at the center).
  const bin = new Uint8Array(rw * rh);
  const on = (y, x) => y >= 0 && x >= 0 && pred[y * rw + x] > DET.thresh;
  for (let y = 0; y < rh; y++) {
    for (let x = 0; x < rw; x++) {
      bin[y * rw + x] = on(y, x) || on(y - 1, x) || on(y, x - 1) || on(y - 1, x - 1) ? 1 : 0;
    }
  }
  // Connected components (8 way). Screenshot text is upright, so a
  // component's bounding box stands in for cv2.minAreaRect of its contour.
  const seen = new Uint8Array(rw * rh);
  const comps = [];
  const stack = [];
  for (let s = 0; s < rw * rh; s++) {
    if (!bin[s] || seen[s]) continue;
    let x0 = rw, y0 = rh, x1 = 0, y1 = 0;
    seen[s] = 1;
    stack.push(s);
    while (stack.length) {
      const p = stack.pop();
      const py = (p / rw) | 0;
      const px = p % rw;
      if (px < x0) x0 = px;
      if (px > x1) x1 = px;
      if (py < y0) y0 = py;
      if (py > y1) y1 = py;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          const ny = py + dy, nx = px + dx;
          if (ny < 0 || nx < 0 || ny >= rh || nx >= rw) continue;
          const q = ny * rw + nx;
          if (bin[q] && !seen[q]) {
            seen[q] = 1;
            stack.push(q);
          }
        }
      }
    }
    comps.push([x0, y0, x1, y1]);
  }
  const boxes = [];
  for (const [x0, y0, x1, y1] of comps.slice(0, 1000)) {
    if (Math.min(x1 - x0, y1 - y0) < DET.minSize) continue;
    let sum = 0;
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) sum += pred[y * rw + x];
    if (sum / ((x1 - x0 + 1) * (y1 - y0 + 1)) < DET.boxThresh) continue;
    const bw = x1 - x0, bh = y1 - y0;
    const d = (bw * bh * DET.unclip) / (2 * (bw + bh)); // pyclipper's offset distance
    if (Math.min(bw, bh) + 2 * d < DET.minSize + 2) continue;
    const sx = (v) => Math.min(Math.max(Math.round((v / rw) * w), 0), w - 1);
    const sy = (v) => Math.min(Math.max(Math.round((v / rh) * h), 0), h - 1);
    const b = [sx(x0 - d), sy(y0 - d), sx(x1 + d), sy(y1 + d)];
    if (b[2] - b[0] <= 3 || b[3] - b[1] <= 3) continue;
    b.core = [sx(x0), sy(y0), sx(x1), sy(y1)];
    boxes.push(b);
  }
  return boxes;
}

function crop(c, [x0, y0, x1, y1]) {
  const w = x1 - x0, h = y1 - y0;
  let out = canvas(w, h);
  out.getContext("2d").drawImage(c, x0, y0, w, h, 0, 0, w, h);
  if (h / w >= 1.5) {
    // Like np.rot90: a quarter turn counterclockwise, for vertical text.
    const r = canvas(h, w);
    const g = r.getContext("2d");
    g.translate(0, w);
    g.rotate(-Math.PI / 2);
    g.drawImage(out, 0, 0);
    out = r;
  }
  return out;
}

async function recognize(crops) {
  const order = crops
    .map((c, i) => [c.width / c.height, i])
    .sort((a, b) => a[0] - b[0])
    .map((p) => p[1]);
  const results = new Array(crops.length);
  for (let b = 0; b < order.length; b += REC.batch) {
    const ids = order.slice(b, b + REC.batch);
    const maxRatio = Math.max(REC.w / REC.h, ...ids.map((i) => crops[i].width / crops[i].height));
    const imgW = Math.trunc(REC.h * maxRatio);
    const data = new Float32Array(ids.length * 3 * REC.h * imgW);
    ids.forEach((i, k) => {
      const c = crops[i];
      const rw = Math.min(imgW, Math.ceil(REC.h * (c.width / c.height)));
      data.set(toTensor(resized(c, rw, REC.h), imgW), k * 3 * REC.h * imgW);
    });
    const input = new ort.Tensor("float32", data, [ids.length, 3, REC.h, imgW]);
    const t = (await rec.run({ [rec.inputNames[0]]: input }))[rec.outputNames[0]];
    const [n, steps, classes] = t.dims;
    for (let k = 0; k < n; k++) {
      // Greedy CTC decoding: best class per step, drop repeats and blanks.
      let text = "";
      let last = -1;
      const probs = [];
      for (let s = 0; s < steps; s++) {
        const base = (k * steps + s) * classes;
        let best = 0, bp = -Infinity;
        for (let cl = 0; cl < classes; cl++) {
          const v = t.data[base + cl];
          if (v > bp) {
            bp = v;
            best = cl;
          }
        }
        if (best !== 0 && best !== last) {
          text += chars[best];
          probs.push(bp);
        }
        last = best;
      }
      const score = probs.length ? probs.reduce((a, v) => a + v, 0) / probs.length : 0;
      results[ids[k]] = { text, score };
    }
  }
  return results;
}

/** Share of the image made of text free graphics (charts, diagrams,
 * photos), as core._graphics_fraction measures it in Python: cells of a
 * small grayscale copy that hold many edges and no text nearby. */
function graphicsFraction(src, lines, width = 640, cell = 16) {
  const scale = Math.min(1, width / src.width);
  const W = Math.max(1, Math.round(src.width * scale));
  const H = Math.max(1, Math.round(src.height * scale));
  const small = canvas(W, H);
  const g = small.getContext("2d");
  g.imageSmoothingEnabled = true;
  g.imageSmoothingQuality = "high"; // Pillow resizes with bicubic
  g.drawImage(src, 0, 0, W, H);
  const px = g.getImageData(0, 0, W, H).data;
  const gray = new Int32Array(W * H);
  for (let i = 0; i < W * H; i++) {
    // Pillow's RGB to L conversion, exactly.
    gray[i] = (px[4 * i] * 19595 + px[4 * i + 1] * 38470 + px[4 * i + 2] * 7471 + 0x8000) >> 16;
  }
  // FIND_EDGES (8 times the pixel minus its 8 neighbors), threshold 40; the
  // 2 pixel border stays blank, as in Python.
  const edge = new Uint8Array(W * H);
  for (let y = 2; y < H - 2; y++) {
    for (let x = 2; x < W - 2; x++) {
      const i = y * W + x;
      const v = 8 * gray[i] - gray[i - 1] - gray[i + 1] - gray[i - W] - gray[i + W]
        - gray[i - W - 1] - gray[i - W + 1] - gray[i + W - 1] - gray[i + W + 1];
      edge[i] = v > 40 ? 1 : 0;
    }
  }
  // Ignore edges within 1.5 text lines of any text: boxes, buttons and
  // underlines frame text and are not graphics.
  const heights = lines.map((l) => l.box[3] - l.box[1]).sort((a, b) => a - b);
  const lineH = heights.length ? heights[heights.length >> 1] : 0;
  const pad = Math.max(4, 1.5 * lineH * scale);
  const mask = new Uint8Array(W * H);
  for (const { box } of lines) {
    const x0 = Math.max(0, Math.round(box[0] * scale - pad)), x1 = Math.min(W - 1, Math.round(box[2] * scale + pad));
    const y0 = Math.max(0, Math.round(box[1] * scale - pad)), y1 = Math.min(H - 1, Math.round(box[3] * scale + pad));
    for (let y = y0; y <= y1; y++) mask.fill(1, y * W + x0, y * W + x1 + 1);
  }
  let total = 0, graphic = 0;
  for (let cy = 0; cy < H; cy += cell) {
    for (let cx = 0; cx < W; cx += cell) {
      total++;
      let hits = 0, n = 0, texty = false;
      for (let y = cy; y < Math.min(H, cy + cell) && !texty; y++) {
        for (let x = cx; x < Math.min(W, cx + cell); x++) {
          n++;
          if (mask[y * W + x]) { texty = true; break; }
          hits += edge[y * W + x];
        }
      }
      if (!texty && n && hits / n > 0.06) graphic++;
    }
  }
  return graphic / Math.max(1, total);
}

/** Switches and checkboxes on text lines: pill shapes and square boxes
 * beside or after a line's text. This version cannot read whether they are
 * on, so the verdict keeps the image when it finds any (see text.js).
 * Circles are not counted: avatars, status dots and icons are round too. */
function controlShapes(src, lines) {
  if (!lines.length) return [];
  const W = src.width, H = src.height;
  const px = src.getContext("2d").getImageData(0, 0, W, H).data;
  const found = [];
  for (const line of lines) {
    // The detector's box is the text plus a small margin; its core is a
    // shrunk kernel (about 8 px for 14 px text), too small to size controls by.
    const th = Math.max(6, line.box[3] - line.box[1]);
    const cy = (line.box[1] + line.box[3]) / 2;
    const y0 = Math.max(0, Math.round(cy - 1.2 * th)), y1 = Math.min(H - 1, Math.round(cy + 1.2 * th));
    const rh = y1 - y0 + 1;
    // The row's background: its most common color (quantized).
    const counts = new Map();
    for (let y = y0; y <= y1; y += 2) for (let x = 0; x < W; x += 2) {
      const i = (y * W + x) * 4;
      const key = ((px[i] >> 3) << 10) | ((px[i + 1] >> 3) << 5) | (px[i + 2] >> 3);
      counts.set(key, (counts.get(key) || 0) + 1);
    }
    let bgKey = 0, best = -1;
    for (const [k, n] of counts) if (n > best) { best = n; bgKey = k; }
    const bg = [((bgKey >> 10) & 31) * 8 + 4, ((bgKey >> 5) & 31) * 8 + 4, (bgKey & 31) * 8 + 4];
    // Ink: far from the background, and not inside any text on this row.
    const ink = new Uint8Array(W * rh);
    for (let y = y0; y <= y1; y++) for (let x = 0; x < W; x++) {
      const i = (y * W + x) * 4;
      const d = Math.hypot(px[i] - bg[0], px[i + 1] - bg[1], px[i + 2] - bg[2]);
      if (d > 45) ink[(y - y0) * W + x] = 1;
    }
    for (const other of lines) {
      const k = other.box, pad = 1;
      if (k[3] < y0 || k[1] > y1) continue;
      const ax = Math.max(0, Math.floor(k[0] - pad)), bx = Math.min(W - 1, Math.ceil(k[2] + pad));
      const ay = Math.max(y0, Math.floor(k[1] - pad)), by = Math.min(y1, Math.ceil(k[3] + pad));
      for (let y = ay; y <= by; y++) ink.fill(0, (y - y0) * W + ax, (y - y0) * W + bx + 1);
    }
    // Components on this row.
    const seen = new Uint8Array(W * rh);
    const stack = [];
    for (let s = 0; s < W * rh; s++) {
      if (!ink[s] || seen[s]) continue;
      let x0 = W, x1 = 0, ya = rh, yb = 0, area = 0;
      seen[s] = 1; stack.push(s);
      while (stack.length) {
        const p = stack.pop(), y = (p / W) | 0, x = p % W;
        area++;
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < ya) ya = y; if (y > yb) yb = y;
        for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
          const ny = y + dy, nx = x + dx;
          if (ny < 0 || nx < 0 || ny >= rh || nx >= W) continue;
          const q = ny * W + nx;
          if (ink[q] && !seen[q]) { seen[q] = 1; stack.push(q); }
        }
      }
      const w = x1 - x0 + 1, h = yb - ya + 1;
      if (ya === 0 || yb === rh - 1) continue; // runs off the row: a panel or a picture, not a control
      if (h < 0.5 * th || h > 1.6 * th || Math.abs(y0 + (ya + yb) / 2 - cy) > 0.8 * th) continue;
      const fill = area / (w * h);
      const aspect = w / h;
      const pill = aspect >= 1.5 && aspect <= 2.9 && fill >= 0.55;
      let square = false;
      if (aspect >= 0.8 && aspect <= 1.25) {
        // All four sides carry ink along most of their length (a frame or a filled box).
        const side = (pts) => pts.filter(([x, y]) => ink[y * W + x]).length / pts.length;
        const top = [], bottom = [], left = [], right = [];
        for (let x = x0 + 2; x <= x1 - 2; x++) { top.push([x, ya]); bottom.push([x, yb]); }
        for (let y = ya + 2; y <= yb - 2; y++) { left.push([x0, y]); right.push([x1, y]); }
        const near = (pts, axis, dir) => pts.map(([x, y]) => axis === "y" ? [x, Math.min(rh - 1, Math.max(0, y + dir))] : [Math.min(W - 1, Math.max(0, x + dir)), y]);
        const sideScore = (pts, axis, dir) => Math.max(side(pts), side(near(pts, axis, dir)));
        square = sideScore(top, "y", 1) > 0.8 && sideScore(bottom, "y", -1) > 0.8 && sideScore(left, "x", 1) > 0.8 && sideScore(right, "x", -1) > 0.8;
      }
      if (pill || square) found.push({ kind: pill ? "switch" : "checkbox", box: [x0, y0 + ya, x1, y0 + yb] });
    }
  }
  return found;
}

/** Read an image (anything createImageBitmap accepts). Returns the text
 * lines with their boxes in the image's own pixels, and timings. */
export async function readImage(source) {
  const t0 = performance.now();
  let bmp;
  try {
    // Phone photos store pixels sideways plus a rotation tag; read them upright.
    bmp = await createImageBitmap(source, { imageOrientation: "from-image" });
  } catch {
    throw new Error("could not open this image; it may be damaged. Try a PNG or JPEG screenshot");
  }
  const width = bmp.width, height = bmp.height;
  let c = canvas(width, height);
  const g = c.getContext("2d");
  g.fillStyle = "white"; // transparent screenshots are read on white
  g.fillRect(0, 0, width, height);
  g.drawImage(bmp, 0, 0);
  bmp.close?.();
  const original = c;
  if (Math.min(width, height) < 8) {
    return { lines: [], width, height, graphics: 0, ms: { detect: 0, read: 0 } }; // no readable text fits
  }
  if (Math.max(width, height) > 8 * Math.min(width, height)) {
    // Detection scales the short side up to 736 px, so a 3 x 400 sliver
    // would become enormous. Pad the short side (right or bottom, so boxes
    // stay valid) to at most 8:1, as the Python package does.
    const p = canvas(Math.max(width, Math.floor(height / 8) + 1), Math.max(height, Math.floor(width / 8) + 1));
    const pg = p.getContext("2d");
    const [r, gg, b] = g.getImageData(0, 0, 1, 1).data;
    pg.fillStyle = `rgb(${r}, ${gg}, ${b})`;
    pg.fillRect(0, 0, p.width, p.height);
    pg.drawImage(c, 0, 0);
    c = p;
  }
  const before = c; // padding only adds to the right or bottom, so its pixels are the image's
  c = withinBounds(c);
  const sx = before.width / c.width, sy = before.height / c.height; // back to the image's pixels
  const boxes = await detect(c);
  const t1 = performance.now();
  const lines = (await recognize(boxes.map((b) => crop(c, b))))
    .map((r, i) => {
      const [x0, y0, x1, y1] = boxes[i];
      const k = boxes[i].core;
      return { text: r.text.trim(), score: r.score, box: [x0 * sx, y0 * sy, x1 * sx, y1 * sy],
               core: [k[0] * sx, k[1] * sy, k[2] * sx, k[3] * sy] };
    })
    .filter((r) => r.score >= REC.textScore && r.text);
  const graphics = graphicsFraction(original, lines);
  const controls = controlShapes(original, lines);
  return { lines, width, height, graphics, controls: controls.length, controlBoxes: controls, ms: { detect: t1 - t0, read: performance.now() - t1 } };
}
