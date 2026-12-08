// On claude.ai: when a screenshot is pasted into the message box, put its
// text there instead, read on this computer, when Seivings judges the text
// good enough. Otherwise the image is pasted as usual. The screenshot stays
// on the clipboard throughout, so the image is always one Ctrl+V away.

const HEADER = "[Screenshot as text, read by Seivings]";
let enabled = true;
let reinjecting = false; // our own synthetic pastes must pass through
let bypassUntil = 0; // after "Use the image instead", the next paste is left alone

chrome.storage.local.get({ enabled: true }).then((v) => { enabled = v.enabled; });
chrome.storage.onChanged.addListener((changes) => {
  if (changes.enabled) enabled = changes.enabled.newValue;
});

const editorOf = (el) => el?.closest?.('[contenteditable="true"], textarea');

window.addEventListener("paste", onPaste, true); // capture: before claude.ai sees it

async function onPaste(e) {
  if (!enabled || reinjecting || Date.now() < bypassUntil) return;
  const dt = e.clipboardData;
  if (!dt) return;
  const images = [...dt.files].filter((f) => f.type.startsWith("image/"));
  // One screenshot and nothing else. Copied web content (text with images)
  // and several files are left to claude.ai.
  if (images.length !== 1 || dt.files.length !== 1 || (dt.getData("text/plain") || "").trim()) return;
  const editor = editorOf(e.target);
  if (!editor) return;
  e.preventDefault();
  e.stopImmediatePropagation();

  const file = images[0];
  const toast = Toast.show("Seivings is reading the screenshot…");
  try {
    const res = await chrome.runtime.sendMessage({ type: "seivings-convert", dataUrl: await dataUrl(file) });
    if (!res || res.error) throw new Error(res?.error || "no answer");
    if (res.verdict !== "use_text") {
      keepImage(editor, file);
      toast.set(`Kept the image: ${firstNote(res)} If it didn't appear, press Ctrl+V again.`, { image: false });
      return;
    }
    insertText(editor, `${HEADER}\n${res.text}`);
    const n = (v) => Math.round(v).toLocaleString();
    toast.set(`${Math.round(res.savedPct)}% fewer tokens: image ~${n(res.originalTokens)}, text ~${n(res.textTokens)}.`, { image: true });
    record(res.originalTokens - res.textTokens);
  } catch (err) {
    keepImage(editor, file); // never lose the user's screenshot
    toast.set("Seivings could not read it, so the image was pasted. If it didn't appear, press Ctrl+V again.", { image: false });
    console.warn("Seivings:", err);
  }
}

function firstNote(res) {
  const note = (res.notes && res.notes[0]) || "the text would lose something.";
  return note.charAt(0).toLowerCase() + note.slice(1);
}

function dataUrl(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result);
    r.onerror = () => reject(r.error);
    r.readAsDataURL(file);
  });
}

function synthPaste(editor, dt) {
  const ev = new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true });
  reinjecting = true;
  try {
    editor.dispatchEvent(ev);
  } finally {
    reinjecting = false;
  }
  return ev.defaultPrevented; // the editor handled it
}

// Paste the image back for claude.ai to attach. If the site ignores a paste
// made by an extension, the screenshot is still on the clipboard: the next
// Ctrl+V within 30 seconds is left alone, so it goes straight to claude.ai.
function keepImage(editor, file) {
  bypassUntil = Date.now() + 30000;
  pasteFile(editor, file);
}

function pasteFile(editor, file) {
  editor.focus();
  const dt = new DataTransfer();
  dt.items.add(file);
  synthPaste(editor, dt);
}

function insertText(editor, text) {
  editor.focus();
  const before = editor.value ?? editor.textContent;
  const dt = new DataTransfer();
  dt.setData("text/plain", text);
  synthPaste(editor, dt);
  // If the editor ignored a synthetic paste, type the text in instead.
  if ((editor.value ?? editor.textContent) === before) document.execCommand("insertText", false, text);
}

async function record(saved) {
  const { stats = { count: 0, saved: 0 } } = await chrome.storage.local.get("stats");
  await chrome.storage.local.set({ stats: { count: stats.count + 1, saved: stats.saved + Math.max(0, saved) } });
}

// A small note in the corner, in its own shadow root so claude.ai's styles
// cannot touch it (and it cannot touch claude.ai).
const Toast = {
  host: null,
  show(message) {
    this.host?.remove();
    const host = document.createElement("div");
    host.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:2147483647";
    const root = host.attachShadow({ mode: "closed" });
    root.innerHTML = `<style>
      .t{font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;background:#1f2430;color:#f3f4f6;border-radius:10px;
         padding:10px 14px;box-shadow:0 6px 24px rgba(0,0,0,.25);max-width:360px;display:flex;gap:10px;align-items:center}
      b{color:#9db4ff;font-weight:600}button{font:inherit;font-size:13px;background:#3a4256;color:#fff;border:0;border-radius:7px;padding:5px 9px;cursor:pointer;white-space:nowrap}
    </style><div class="t"><span><b>Seivings</b> <span class="m"></span></span></div>`;
    root.querySelector(".m").textContent = message;
    document.documentElement.append(host);
    this.host = host;
    const timer = { id: 0 };
    return {
      set: (text, { image }) => {
        root.querySelector(".m").textContent = text;
        const box = root.querySelector(".t");
        if (image) {
          const b = document.createElement("button");
          b.textContent = "Use the image instead";
          b.onclick = () => {
            bypassUntil = Date.now() + 30000;
            root.querySelector(".m").textContent = "Press Ctrl+Z to remove the text, then Ctrl+V to paste the image.";
            b.remove();
            clearTimeout(timer.id);
            timer.id = setTimeout(() => host.remove(), 12000);
          };
          box.append(b);
        }
        clearTimeout(timer.id);
        timer.id = setTimeout(() => host.remove(), image ? 9000 : 7000);
      },
    };
  },
};
