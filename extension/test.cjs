// Loads the built extension in Chromium and pastes screenshots into a
// stand-in for claude.ai's message box (served at https://claude.ai/ by the
// test, so the real site is never contacted). Checks the mechanics: the paste
// is caught, read on the computer, and replaced by text, or the image is kept.
//
//   node extension/test.cjs <extension dist> <fixtures dir>

const fs = require("fs");
const os = require("os");
const path = require("path");
const { chromium } = require("playwright");

const [dist, fixtures] = process.argv.slice(2);

// Like claude.ai: pasted files become attachments, pasted text goes into the
// box. Synthetic pastes are handled too, as rich editors do.
const MOCK = `<!doctype html><meta charset="utf-8"><title>Claude</title>
<div id="attachments"></div>
<div id="box" contenteditable="true" style="min-height:80px;border:1px solid #ccc"></div>
<script>
  const box = document.getElementById("box");
  box.addEventListener("paste", (e) => {
    const files = [...e.clipboardData.files];
    if (files.length) {
      e.preventDefault();
      for (const f of files) {
        const a = document.createElement("div");
        a.className = "attachment";
        a.textContent = "attached " + f.type + " " + f.size;
        document.getElementById("attachments").append(a);
      }
      return;
    }
    const text = e.clipboardData.getData("text/plain");
    if (text) {
      e.preventDefault();
      // claude.ai also inserts a moment later, one paragraph per line
      setTimeout(() => {
        for (const line of text.split("\\n")) {
          const p = document.createElement("p");
          p.textContent = line;
          box.append(p);
        }
      }, 50);
    }
  });
</script>`;

async function paste(page, file, { withText = "" } = {}) {
  const bytes = fs.readFileSync(file).toString("base64");
  await page.evaluate(async ({ bytes, name, withText }) => {
    const box = document.getElementById("box");
    box.focus();
    const blob = await (await fetch("data:image/png;base64," + bytes)).blob();
    const dt = new DataTransfer();
    dt.items.add(new File([blob], name, { type: "image/png" }));
    if (withText) dt.setData("text/plain", withText);
    box.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
  }, { bytes, name: path.basename(file), withText });
}

async function settle(page) {
  // Wait for the extension's note to finish ("reading" changes to a result).
  await page.waitForFunction(() => {
    const host = [...document.documentElement.children].find((el) => el.shadowRoot === null && el.style.position === "fixed");
    return !host || true;
  });
  for (let i = 0; i < 120; i++) {
    const state = await page.evaluate(() => ({
      text: document.getElementById("box").textContent,
      attachments: document.querySelectorAll(".attachment").length,
    }));
    if (state.text || state.attachments) return state;
    await page.waitForTimeout(250);
  }
  return { text: "", attachments: 0 };
}

(async () => {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "seivings-ext-"));
  const context = await chromium.launchPersistentContext(profile, {
    channel: "chromium",
    headless: true,
    args: [`--disable-extensions-except=${dist}`, `--load-extension=${dist}`],
  });
  await context.route("https://claude.ai/**", (route) => route.fulfill({ contentType: "text/html", body: MOCK }));
  const results = {};
  const fresh = async () => {
    const page = await context.newPage();
    page.on("console", (m) => { if (m.type() === "warning" || m.type() === "error") results.console = (results.console || []).concat(m.text()); });
    await page.goto("https://claude.ai/new");
    await page.bringToFront(); // a focused tab, as when a person pastes
    await page.waitForTimeout(800);
    return page;
  };

  let page = await fresh();
  let t0 = Date.now();
  await paste(page, path.join(fixtures, "chat.png"));
  results.screenshot = { ...(await settle(page)), seconds: (Date.now() - t0) / 1000 };
  await page.close();

  // Switches whose state this version cannot read: the image must be kept.
  page = await fresh();
  await paste(page, path.join(fixtures, "settings.png"));
  results.switches = await settle(page);
  await page.close();

  page = await fresh();
  t0 = Date.now();
  await paste(page, path.join(fixtures, "dashboard.png"));
  results.chart = { ...(await settle(page)), seconds: (Date.now() - t0) / 1000 };
  await page.close();

  // "Use the image instead": one click takes the text out and attaches the picture.
  page = await fresh();
  await page.evaluate(() => { const p = document.createElement("p"); p.textContent = "Where is the deploy button?"; document.getElementById("box").append(p); });
  await paste(page, path.join(fixtures, "chat.png"));
  await settle(page);
  await page.waitForFunction(() => document.getElementById("box").textContent.includes("[Screenshot as text"), null, { timeout: 30000 }).catch(() => {});
  await page.getByRole("button", { name: "Use the image instead" }).click({ timeout: 10000 }).catch((e) => { results.useImageError = e.message.split("\n")[0]; });
  await page.waitForTimeout(500);
  results.useImage = await page.evaluate(() => ({
    text: document.getElementById("box").textContent,
    attachments: document.querySelectorAll(".attachment").length,
  }));
  // A screenshot pasted right after a swap is converted as usual.
  await paste(page, path.join(fixtures, "chat.png"));
  await page.waitForFunction(() => document.getElementById("box").textContent.includes("[Screenshot as text"), null, { timeout: 30000 }).catch(() => {});
  results.afterSwap = await page.evaluate(() => document.getElementById("box").textContent.includes("[Screenshot as text"));
  await page.close();

  // Text the person already edited is never deleted by guesswork, and the picture is not pasted on top of it.
  page = await fresh();
  await paste(page, path.join(fixtures, "chat.png"));
  await settle(page);
  await page.waitForFunction(() => document.getElementById("box").textContent.includes("[Screenshot as text"), null, { timeout: 30000 }).catch(() => {});
  await page.evaluate(() => { const ps = document.querySelectorAll("#box p"); ps[ps.length - 1].textContent = "edited by me"; });
  await page.getByRole("button", { name: "Use the image instead" }).click({ timeout: 10000 }).catch(() => {});
  await page.waitForTimeout(500);
  results.editedSwap = await page.evaluate(() => ({
    kept: document.getElementById("box").textContent.includes("edited by me"),
    attachments: document.querySelectorAll(".attachment").length,
  }));
  await page.close();

  page = await fresh();
  await paste(page, path.join(fixtures, "chat.png"), { withText: "copied from a web page" });
  results.mixedClipboard = await settle(page);
  await page.close();

  const worker = context.serviceWorkers().find((w) => w.url().startsWith("chrome-extension://"));
  if (worker) await worker.evaluate(() => chrome.storage.local.set({ enabled: false }));
  page = await fresh();
  await paste(page, path.join(fixtures, "chat.png"));
  results.disabled = await settle(page);
  if (worker) results.stats = await worker.evaluate(() => chrome.storage.local.get(["stats", "lastPaste"]));

  await context.close();
  fs.rmSync(profile, { recursive: true, force: true });
  process.stdout.write(JSON.stringify(results, null, 1) + "\n");
  const once = (t) => t.split("[Screenshot as text, read by Seivings]").length === 2; // inserted exactly once
  const ok = results.screenshot.text.startsWith("[Screenshot as text, read by Seivings]") && results.screenshot.text.includes("My deploy fails")
    && once(results.screenshot.text)
    && results.screenshot.attachments === 0
    && results.switches.attachments === 1 && !results.switches.text
    && results.chart.attachments === 1 && !results.chart.text
    && results.useImage.attachments === 1 && !results.useImage.text.includes("[Screenshot as text")
    && results.useImage.text.includes("Where is the deploy button?") // what the person typed stays
    && results.afterSwap === true
    && results.editedSwap.kept && results.editedSwap.attachments === 0
    && results.mixedClipboard.attachments === 1 && results.disabled.attachments === 1
    // Totals: the first screenshot (1), the swapped one undone (0), the one pasted after
    // the swap (1), and the edited one, left alone so not undone (1).
    && (results.stats?.stats?.count || 0) === 3;
  console.log(ok ? "PASS" : "FAIL");
  process.exitCode = ok ? 0 : 1;
})();
