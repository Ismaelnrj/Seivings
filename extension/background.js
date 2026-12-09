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

// Chrome adds content scripts only to pages opened after an install or an
// update. Start Seivings in claude.ai tabs that are already open, so nobody
// has to reload them.
chrome.runtime.onInstalled.addListener(async () => {
  const tabs = await chrome.tabs.query({ url: "https://claude.ai/*" });
  for (const tab of tabs) {
    chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] }).catch(() => {});
  }
});
