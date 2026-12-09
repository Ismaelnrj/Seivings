// The hidden page that reads screenshots: same OCR, reading order and
// verdict as the Seivings web page (ocr.js and text.js are copied from web/).
// Hidden extension pages get only part of chrome.runtime (no getManifest),
// so the listener is registered first and uses nothing else.
import { load, readImage } from "./ocr.js";
import { convert } from "./text.js";

let ready = null;

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg?.type !== "seivings-read") return false;
  (async () => {
    const info = (await ready) ?? (await (ready = load(".")));
    const t0 = performance.now();
    const blob = await (await fetch(msg.dataUrl)).blob();
    const res = convert(await readImage(blob));
    return { ...res, ms: performance.now() - t0, threads: info.threads };
  })().then(reply, (err) => {
    ready = null; // try loading again next time
    reply({ error: String(err?.message || err) });
  });
  return true;
});

ready = load(".").catch(() => null); // start loading the models before the first paste
