const $ = (id) => document.getElementById(id);
chrome.storage.local.get({ enabled: true, stats: { count: 0, saved: 0 } }).then(({ enabled, stats }) => {
  $("on").checked = enabled;
  $("saved").textContent = Math.round(stats.saved).toLocaleString();
  $("count").textContent = stats.count.toLocaleString();
});
$("on").addEventListener("change", (e) => chrome.storage.local.set({ enabled: e.target.checked }));
