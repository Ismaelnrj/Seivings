// Open the built page in headless Chromium, as a visitor would, and convert
// test images with it. Used by web/check.py.
//
//   node web/run.cjs <dist dir> <image dir> <image> [<image> ...]
//
// The server sends no isolation headers, like GitHub Pages: the page must get
// threads through coi-serviceworker on its own. Prints JSON on stdout.

const http = require("http");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [dist, imgDir, ...images] = process.argv.slice(2);
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm",
                ".json": "application/json", ".onnx": "application/octet-stream", ".png": "image/png", ".txt": "text/plain" };

const server = http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split("?")[0]);
  const file = url.startsWith("/img/") ? path.join(imgDir, url.slice(5)) : path.join(dist, url === "/" ? "index.html" : url);
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
    res.end(data);
  });
});

server.listen(0, "127.0.0.1", async () => {
  const base = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  const t0 = Date.now();
  await page.goto(`${base}/`);
  // coi-serviceworker reloads the page once to turn on isolation.
  await page.waitForFunction(() => globalThis.crossOriginIsolated && globalThis.seivingsReady, null, { timeout: 60000 });
  const info = await page.evaluate(() => globalThis.seivingsReady());
  const out = { isolated: await page.evaluate(() => crossOriginIsolated), threads: info.threads,
                loadMs: Date.now() - t0, status: await page.textContent("#status"), results: {}, errors };
  for (const name of images) {
    try {
      out.results[name] = await page.evaluate((u) => globalThis.seivingsConvert(u), `/img/${name}`);
    } catch (e) {
      out.results[name] = { error: String(e).split("\n")[0] };
    }
  }
  // The visible flow too: choose a file, then read what the page shows.
  const shown = images.find((n) => !out.results[n].error);
  if (shown) {
    await page.setInputFiles("#file", path.join(imgDir, shown));
    await page.waitForSelector("#result:not([hidden])", { timeout: 60000 });
    out.ui = { saved: await page.textContent("#saved"), verdict: await page.textContent("#verdict"),
               text: await page.inputValue("#text"), status: await page.textContent("#status") };
  }
  await browser.close();
  server.close();
  process.stdout.write(JSON.stringify(out));
});
