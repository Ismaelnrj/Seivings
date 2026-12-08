// Relays screenshots from claude.ai to a hidden extension page that reads
// them with the OCR models. Nothing leaves the computer.

let creating = null;

async function ensureReader() {
  if (await chrome.offscreen.hasDocument()) return;
  creating ??= chrome.offscreen.createDocument({
    url: "offscreen.html",
    reasons: ["WORKERS"],
    justification: "Reads pasted screenshots with an OCR model running in WebAssembly workers.",
  });
  try {
    await creating;
  } finally {
    creating = null;
  }
}

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg?.type !== "seivings-convert") return false;
  ensureReader()
    .then(() => chrome.runtime.sendMessage({ type: "seivings-read", dataUrl: msg.dataUrl }))
    .then(reply, (err) => reply({ error: String(err?.message || err) }));
  return true; // reply comes later
});
