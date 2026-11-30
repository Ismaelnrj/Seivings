// Regenerates the real browser screenshots used as test fixtures, plus the
// exact text on each page. Needs Node and Playwright:
//   node tests/fixtures/make_screenshots.js
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright');
const pages = {
form: `<body style="margin:0;font-family:system-ui,sans-serif;background:#fff;color:#222">
<div style="display:flex;background:#f5f5f5;border-bottom:1px solid #ddd;font-size:18px">
<div style="background:#0d6efd;color:#fff;padding:14px 22px">GitHub</div><div style="padding:14px 22px">GitLab</div><div style="padding:14px 22px">Google</div></div>
<div style="max-width:560px;padding:20px 28px">
<p style="font-size:16px">Read more about GitHub Actions' OpenID Connect support <a href="#">here</a>.</p>
${[['PyPI Project Name','seivings','','The project that will be created on PyPI when this publisher is used'],['Owner','Ismaelnrj','','The GitHub organization name or GitHub username that owns the repository'],['Repository name','Seivings','','The name of the GitHub repository that contains the publishing workflow'],['Workflow name','','workflow.yml','The filename of the publishing workflow.']].map(([l,v,ph,h])=>`<div style="margin:18px 0"><div style="font-weight:600;font-size:16px;margin-bottom:6px">${l} <span style="font-weight:400;color:#555">(required)</span></div><input value="${v}" placeholder="${ph}" style="width:100%;box-sizing:border-box;font-size:16px;padding:10px;border:1px solid #888;border-radius:4px"><div style="font-size:13px;color:#444;margin-top:6px">${h}</div></div>`).join('')}
</div></body>`,
chat: `<body style="margin:0;font-family:system-ui,sans-serif;background:#f4f4f5">
<div style="display:flex;height:100vh"><aside style="width:240px;background:#18181b;color:#a1a1aa;padding:16px;font-size:13px">
<div style="color:#fff;font-weight:600;margin-bottom:12px">Chats</div><div>Deploy fails on CI</div><div>Refactor auth module</div><div>SQL index question</div><div>Weekly planning</div></aside>
<main style="flex:1;padding:24px;font-size:15px;line-height:1.5">
<div style="background:#fff;border-radius:12px;padding:12px 16px;max-width:560px;margin-bottom:12px">My deploy fails with <code>Error: ENOENT: no such file or directory, open '/app/config/prod.json'</code>. It worked yesterday.</div>
<div style="background:#2563eb;color:#fff;border-radius:12px;padding:12px 16px;max-width:560px;margin:0 0 12px auto">The build step no longer copies the config folder. Check the Dockerfile: the COPY line was changed to COPY src/ ./src/ in the last commit.</div>
<div style="background:#fff;border-radius:12px;padding:12px 16px;max-width:560px">Yes, that was it. Thanks! How do I stop this from happening again?</div></main></div></body>`,
dashboard: `<body style="margin:0;font-family:system-ui,sans-serif;background:#fff;color:#111">
<header style="padding:14px 24px;border-bottom:1px solid #e5e7eb;font-weight:600">Acme Analytics <span style="color:#6b7280;font-weight:400;font-size:13px;margin-left:16px">Last 30 days</span></header>
<div style="display:flex;gap:16px;padding:24px">
${[['Revenue','$48,210','+12.4%'],['Active users','3,914','+5.1%'],['Churn','2.3%','-0.4%'],['Avg. session','6m 12s','+0.8%']].map(([a,b,c])=>`<div style="flex:1;border:1px solid #e5e7eb;border-radius:10px;padding:16px"><div style="color:#6b7280;font-size:12px">${a}</div><div style="font-size:24px;font-weight:600">${b}</div><div style="color:#16a34a;font-size:12px">${c}</div></div>`).join('')}
</div><div style="margin:0 24px;border:1px solid #e5e7eb;border-radius:10px;padding:16px"><div style="font-size:13px;color:#6b7280;margin-bottom:8px">Daily revenue</div>
<svg width="100%" height="260" viewBox="0 0 900 260">${Array.from({length:30},(_,i)=>`<rect x="${i*30+5}" y="${260-(80+Math.round(120*Math.abs(Math.sin(i/3))))}" width="20" height="${80+Math.round(120*Math.abs(Math.sin(i/3)))}" fill="#6366f1"/>`).join('')}</svg></div></body>`,
settings: `<body style="margin:0;font-family:system-ui,sans-serif;background:#fafafa;color:#27272a">
<div style="max-width:720px;margin:32px auto;background:#fff;border:1px solid #e4e4e7;border-radius:12px;padding:24px">
<h2 style="margin:0 0 4px;font-size:18px">Notification settings</h2><p style="margin:0 0 20px;color:#71717a;font-size:13px">Choose how and when we contact you.</p>
${[['Email alerts','Get an email when a build fails.',true],['Weekly digest','A summary of activity every Monday at 9:00.',false],['Mentions','Notify me when someone mentions @me in a comment.',true],['Marketing','Product news and offers. You can unsubscribe at any time.',false]].map(([t,d,on])=>`<div style="display:flex;justify-content:space-between;align-items:center;padding:12px 0;border-top:1px solid #f4f4f5"><div><div style="font-size:14px;font-weight:500">${t}</div><div style="font-size:12px;color:#a1a1aa">${d}</div></div><div style="width:40px;height:22px;border-radius:11px;background:${on?'#22c55e':'#d4d4d8'}"></div></div>`).join('')}
<button style="margin-top:16px;background:#18181b;color:#fff;border:0;border-radius:8px;padding:8px 14px;font-size:13px">Save changes</button></div></body>`
};
(async () => {
  const browser = await chromium.launch();
  const only = process.argv.slice(2);  // optional: page names to regenerate
  for (const [name, html] of Object.entries(pages)) {
    if (only.length && !only.includes(name)) continue;
    const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
    await page.setContent(html);
    await page.screenshot({ path: path.join(__dirname, `${name}.png`) });
    fs.writeFileSync(path.join(__dirname, `${name}.txt`), await page.evaluate(() => [document.body.innerText, ...[...document.querySelectorAll('input')].map(i => i.value || i.placeholder)].join('\n')));
    await page.close();
  }
  await browser.close();
})();
