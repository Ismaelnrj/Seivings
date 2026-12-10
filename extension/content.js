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

const editorOf = (el) => el?.closest?.('[contenteditable="true"], [contenteditable=""], textarea');

// Runs at document_start, so this capture listener on window is registered
// before any of claude.ai's own code and sees every paste first. After an
// install or update the background also starts a copy in open tabs. The
// newest copy takes over: it tells older ones, through the page itself
// (which every copy shares), to stop listening.
const SELF = Math.random().toString(36).slice(2);
document.addEventListener("seivings-takeover", (e) => {
  if (e.detail !== SELF) window.removeEventListener("paste", onPaste, true);
});
document.dispatchEvent(new CustomEvent("seivings-takeover", { detail: SELF }));
window.addEventListener("paste", onPaste, true);

// What happened at the last paste, shown in the extension's window, so a
// problem can be described in one line. Metadata only, never the content.
function note(action, extra = {}) {
  chrome.storage.local.set({ lastPaste: { time: Date.now(), page: location.pathname.split("/")[1] || "home", action, ...extra } });
}

// The screenshot, from the clipboard's file list or, when Chrome only lists
// it as an item, from the items.
function screenshotIn(dt) {
  const files = [...dt.files];
  const fromItems = [...(dt.items || [])].filter((i) => i.kind === "file").map((i) => i.getAsFile()).filter(Boolean);
  const all = files.length ? files : fromItems;
  return { all, images: all.filter((f) => f.type.startsWith("image/")) };
}

async function onPaste(e) {
  // After an update, the previous copy of this script is cut off from the
  // extension; it steps aside and leaves the paste to the new copy.
  if (!chrome.runtime?.id) {
    window.removeEventListener("paste", onPaste, true);
    return;
  }
  if (reinjecting) return;
  const dt = e.clipboardData;
  if (!dt) return;
  const { all, images } = screenshotIn(dt);
  const types = [...dt.types].join(", ");
  if (!images.length) return; // ordinary text pastes are not recorded
  if (!enabled) return note("ignored: Seivings is switched off", { types });
  if (Date.now() < bypassUntil) return note("passed through: image requested", { types });
  // One screenshot and nothing else. Copied web content (text with images)
  // and several files are left to claude.ai.
  if (images.length !== 1 || all.length !== 1) return note(`ignored: ${all.length} files pasted`, { types });
  if ((dt.getData("text/plain") || "").trim()) return note("ignored: the clipboard also holds text", { types });
  const editor = editorOf(e.target) || editorOf(document.activeElement);
  if (!editor) return note("ignored: not pasted into a message box", { types, target: e.target?.tagName || "?" });
  e.preventDefault();
  e.stopImmediatePropagation();

  const file = images[0];
  const toast = Toast.show("Seivings is reading the screenshot…");
  const t0 = performance.now();
  try {
    const res = await chrome.runtime.sendMessage({ type: "seivings-convert", dataUrl: await dataUrl(file) });
    if (!res || res.error) throw new Error(res?.error || "no answer");
    const seconds = ((performance.now() - t0) / 1000).toFixed(1);
    if (res.verdict !== "use_text") {
      keepImage(editor, file);
      toast.set(`Kept the image: ${firstNote(res)} If it didn't appear, press Ctrl+V again.`);
      return note(`kept the image (${res.verdict})`, { types, seconds });
    }
    const text = `${HEADER}\n${res.text}`;
    const inserted = insertText(editor, text);
    const n = (v) => Math.round(v).toLocaleString();
    const saved = res.originalTokens - res.textTokens;
    toast.set(`${Math.round(res.savedPct)}% fewer tokens: image ~${n(res.originalTokens)}, text ~${n(res.textTokens)}.`, {
      onImage: () => useImage(editor, file, text, saved),
    });
    record(saved, 1);
    note(`converted to text (${Math.round(res.savedPct)}% fewer tokens)`, { types, seconds, inserted });
  } catch (err) {
    keepImage(editor, file); // never lose the user's screenshot
    toast.set("Seivings could not read it, so the image was pasted. If it didn't appear, press Ctrl+V again.");
    note("error: " + String(err?.message || err).slice(0, 120), { types });
    console.warn("Seivings:", err);
  }
}

// Once ever, a sign that it is running here.
chrome.storage.local.get({ greeted: false }).then(({ greeted }) => {
  if (greeted) return;
  const show = () => {
    Toast.show("is on. Paste a screenshot into the message box to try it.").set(
      "is on. Paste a screenshot into the message box to try it.");
    chrome.storage.local.set({ greeted: true });
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", show, { once: true });
  else show();
});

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

// "Use the image instead": take out the text Seivings put in and paste the
// screenshot itself, in one click. Whatever else is in the message box stays.
// If the site does not let either step happen, say which keys finish the job.
function useImage(editor, file, text, saved) {
  const removed = removeInserted(editor, text);
  if (!removed) {
    // The text was changed or moved: never delete by guesswork, and never
    // add the picture on top of it. The next Ctrl+V passes the picture through.
    bypassUntil = Date.now() + 30000;
    note("switched to the image", { removed, attached: false });
    return "The text was changed, so it was left alone. Delete it, then press Ctrl+V to paste the picture.";
  }
  record(saved, -1); // undo this conversion in the totals
  const attached = pasteFile(editor, file);
  // Only when the picture did not go in does the next Ctrl+V skip Seivings.
  bypassUntil = attached ? 0 : Date.now() + 30000;
  note("switched to the image", { removed, attached });
  return attached ? "Sent the picture instead." : "Took the text out. Press Ctrl+V to paste the picture.";
}

// Finds the text Seivings inserted (its header line through its last line,
// however the editor split it into paragraphs) and deletes just that.
function removeInserted(editor, text) {
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
  // Success means one fewer Seivings text than before (an earlier screenshot's text may still be there).
  const count = () => (("value" in editor && typeof editor.value === "string") ? editor.value : editor.textContent).split(HEADER).length - 1;
  const before = count();
  const last = lines[lines.length - 1];
  if ("value" in editor && typeof editor.value === "string") {
    const start = editor.value.lastIndexOf(HEADER);
    const lastAt = start < 0 ? -1 : editor.value.indexOf(last, start);
    if (lastAt < 0) return false; // changed since it was inserted
    const end = lastAt + last.length;
    editor.focus();
    editor.setSelectionRange(start, end);
    if (!document.execCommand("delete") || count() === before) editor.setRangeText("", start, end, "end");
    return count() < before;
  }
  const walker = document.createTreeWalker(editor, NodeFilter.SHOW_TEXT);
  const nodes = [];
  for (let n = walker.nextNode(); n; n = walker.nextNode()) nodes.push(n);
  let from = -1;
  for (let i = nodes.length - 1; i >= 0; i--) if (nodes[i].data.includes(HEADER)) { from = i; break; }
  if (from < 0) return false;
  // Walk forward line by line until the inserted text's last line.
  let want = 0;
  let endNode = null;
  let endOffset = 0;
  for (let i = from; i < nodes.length && !endNode; i++) {
    let pos = i === from ? nodes[i].data.indexOf(HEADER) : 0;
    while (want < lines.length) {
      const at = nodes[i].data.indexOf(lines[want], pos);
      if (at < 0) break;
      pos = at + lines[want].length;
      want++;
    }
    if (want === lines.length) { endNode = nodes[i]; endOffset = pos; }
  }
  if (!endNode) return false;
  const range = document.createRange();
  range.setStart(nodes[from], nodes[from].data.indexOf(HEADER));
  range.setEnd(endNode, endOffset);
  editor.focus();
  const sel = getSelection();
  sel.removeAllRanges();
  sel.addRange(range);
  if (!document.execCommand("delete") || count() === before) {
    range.deleteContents(); // editors that ignore the command still see the change
    editor.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "deleteContent" }));
  }
  return count() < before;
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
  return synthPaste(editor, dt); // true when the editor took it
}

function insertText(editor, text) {
  editor.focus();
  const dt = new DataTransfer();
  dt.setData("text/plain", text);
  // An editor that takes a paste says so by cancelling its default action,
  // even when it inserts the text a moment later (claude.ai does). Checking
  // the content right away instead made the text appear twice.
  if (synthPaste(editor, dt)) return "paste";
  // Only if the editor ignored the paste, type the text in instead.
  const before = editor.value ?? editor.textContent;
  document.execCommand("insertText", false, text);
  return (editor.value ?? editor.textContent) !== before ? "typed" : "failed";
}

async function record(saved, count) {
  const { stats = { count: 0, saved: 0 } } = await chrome.storage.local.get("stats");
  await chrome.storage.local.set({ stats: {
    count: Math.max(0, stats.count + count),
    saved: Math.max(0, stats.saved + (count > 0 ? Math.max(0, saved) : -Math.max(0, saved))),
  } });
}

// A small note in the corner, in its own shadow root so claude.ai's styles
// cannot touch it (and it cannot touch claude.ai). Open, so assistive tools
// and tests can reach its button; it holds no private data.
const Toast = {
  host: null,
  show(message) {
    this.host?.remove();
    const host = document.createElement("div");
    host.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:2147483647";
    const root = host.attachShadow({ mode: "open" });
    root.innerHTML = `<style>
      .t{font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;background:#1a2221;color:#dfe6e3;border-radius:12px;
         padding:10px 14px;box-shadow:0 8px 24px rgba(0,0,0,.25);max-width:380px;display:flex;gap:12px;align-items:center}
      b{color:#e0b958;font-weight:600}
      button{font:inherit;font-size:13px;background:#2a3331;color:#dfe6e3;border:1px solid rgba(223,230,227,.2);border-radius:8px;
             padding:6px 10px;cursor:pointer;white-space:nowrap;transition:background-color 150ms}
      button:hover{background:#34403e}button:focus-visible{outline:2px solid #e0b958;outline-offset:2px}
    </style><div class="t" role="status"><span><b>Seivings</b> <span class="m"></span></span></div>`;
    root.querySelector(".m").textContent = message;
    document.documentElement.append(host);
    this.host = host;
    const timer = { id: 0 };
    return {
      set: (text, { onImage } = {}) => {
        root.querySelector(".m").textContent = text;
        const box = root.querySelector(".t");
        if (onImage) {
          const b = document.createElement("button");
          b.textContent = "Use the image instead";
          b.onclick = () => {
            root.querySelector(".m").textContent = onImage();
            b.remove();
            clearTimeout(timer.id);
            timer.id = setTimeout(() => host.remove(), 12000);
          };
          box.append(b);
        }
        clearTimeout(timer.id);
        timer.id = setTimeout(() => host.remove(), onImage ? 20000 : 7000);
      },
    };
  },
};
