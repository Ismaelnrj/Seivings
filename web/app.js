import { load, readImage } from "./ocr.js";
import { convert } from "./text.js";

const $ = (id) => document.getElementById(id);
const status = (msg) => { $("status").textContent = msg; };
const VERDICTS = {
  use_text: "Use the text",
  review: "Check the text",
  keep_original: "Send the image",
};

let ready = null;
let busy = false;
// Phones and tablets: no Ctrl+V or dragging, and screenshots land in Photos.
const touch = matchMedia("(pointer: coarse)").matches;
if (touch) $("hint").textContent = "Take a screenshot, then choose it from your photos, or tap Paste if you copied it.";

function start() {
  const t0 = performance.now();
  ready = load(".", globalThis.SEIVINGS_VERSION || "dev").then(
    (info) => {
      status(`Ready. Choose, paste or drop a screenshot.`);
      return { ...info, ms: performance.now() - t0 };
    },
    (err) => {
      status(`Could not load the reading models: ${err.message}. Reload the page to try again.`);
      throw err;
    },
  );
}

async function handle(blob) {
  if (!blob || busy) return;
  if (!blob.type.startsWith("image/")) {
    status("That is not an image. Choose a screenshot or photo.");
    return;
  }
  busy = true;
  $("result").hidden = true;
  try {
    status("Getting ready… (the first time downloads the reading models)");
    await ready;
    status("Reading the screenshot…");
    const t0 = performance.now();
    const ocr = await readImage(blob);
    const res = convert(ocr);
    show(res, (performance.now() - t0) / 1000);
  } catch (err) {
    status(`Something went wrong: ${err.message}`);
  } finally {
    busy = false;
  }
}

function show(res, seconds) {
  const n = (v) => Math.round(v).toLocaleString("en-US");
  $("saved").textContent = res.verdict === "keep_original" ? "Send the image" : `${Math.round(res.savedPct)}% fewer tokens`;
  $("verdict").textContent = VERDICTS[res.verdict];
  $("verdict").className = `badge ${res.verdict}`;
  $("imageTokens").textContent = `~${n(res.originalTokens)} tokens`;
  $("textTokens").textContent = `~${n(res.textTokens)} tokens`;
  // The text bar starts as long as the image bar and shrinks to its share: the one animation on the page.
  const share = res.originalTokens > 0 ? Math.min(1, res.textTokens / res.originalTokens) : 1;
  $("textBar").style.setProperty("--w", "100%");
  $("notes").replaceChildren(...res.notes.map((t) => Object.assign(document.createElement("li"), { textContent: t })));
  $("text").value = res.text;
  $("copy").disabled = !res.text;
  $("result").hidden = false;
  requestAnimationFrame(() => requestAnimationFrame(() => $("textBar").style.setProperty("--w", `${(share * 100).toFixed(1)}%`)));
  if (touch) $("result").scrollIntoView({ behavior: "smooth", block: "start" });
  status(`Read in ${seconds.toFixed(1)} s.` + (res.verdict === "use_text" ? " Copy the text and paste it into Claude." : ""));
}

async function copy() {
  const text = $("text").value;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    $("text").select(); // older browsers: copy the selection
    document.execCommand("copy");
  }
  status("Copied. Paste it into Claude.");
}

async function pasteButton() {
  if (!navigator.clipboard?.read) {
    status("This browser cannot read the clipboard from a button. Press Ctrl+V, or choose the screenshot instead.");
    return;
  }
  try {
    for (const item of await navigator.clipboard.read()) {
      const type = item.types.find((t) => t.startsWith("image/"));
      if (type) return handle(await item.getType(type));
    }
    status("The clipboard holds no image. Take a screenshot first, or choose one.");
  } catch {
    status("The browser did not allow reading the clipboard. Press Ctrl+V, or choose the screenshot instead.");
  }
}

$("file").addEventListener("change", (e) => {
  handle(e.target.files[0]);
  e.target.value = "";
});
$("paste").addEventListener("click", pasteButton);
$("copy").addEventListener("click", copy);
$("again").addEventListener("click", () => {
  $("result").hidden = true;
  status("Ready. Choose, paste or drop a screenshot.");
  window.scrollTo({ top: 0, behavior: "smooth" });
});
document.addEventListener("paste", (e) => {
  const file = [...(e.clipboardData?.files || [])].find((f) => f.type.startsWith("image/"));
  if (file) {
    e.preventDefault();
    handle(file);
  }
});
const drop = $("drop");
for (const ev of ["dragenter", "dragover"]) {
  drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); });
}
for (const ev of ["dragleave", "drop"]) {
  drop.addEventListener(ev, () => drop.classList.remove("over"));
}
drop.addEventListener("drop", (e) => {
  e.preventDefault();
  handle([...e.dataTransfer.files].find((f) => f.type.startsWith("image/")));
});

// For tests: convert an image URL and return the result.
globalThis.seivingsConvert = async (url) => {
  await ready;
  const t0 = performance.now();
  const ocr = await readImage(await (await fetch(url)).blob());
  return { ...convert(ocr), ms: performance.now() - t0, lines: ocr.lines.length };
};
globalThis.seivingsReady = () => ready;

start();
