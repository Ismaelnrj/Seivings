const $ = (id) => document.getElementById(id);
chrome.storage.local.get({ enabled: true, stats: { count: 0, saved: 0 } }).then(({ enabled, stats }) => {
  $("on").checked = enabled;
  $("saved").textContent = Math.round(stats.saved).toLocaleString();
  $("count").textContent = stats.count.toLocaleString();
});
$("on").addEventListener("change", (e) => chrome.storage.local.set({ enabled: e.target.checked }));

chrome.storage.local.get({ lastPaste: null }).then(({ lastPaste: l }) => {
  if (!l) {
    $("hint").textContent = "Nothing seen yet. If claude.ai was open before you installed Seivings, reload it (F5), then paste a screenshot.";
    return;
  }
  const when = new Date(l.time).toLocaleTimeString();
  $("last").textContent = `${when}, ${l.action}` + (l.seconds ? ` in ${l.seconds} s` : "") + (l.inserted === "failed" ? " (but the text could not be inserted)" : "");
});
