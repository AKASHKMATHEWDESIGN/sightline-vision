// Headless-browser scraper for Coffee Board of India pages whose PDFs sit behind
// ASP.NET __doPostBack links (not reachable with plain curl/requests).
// Usage: NODE_PATH=$(npm root -g) node scrape_coffeeboard.js <outdir>
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const out = process.argv[2] || 'cb_out';
fs.mkdirSync(out, { recursive: true });
const PAGES = [
  'https://coffeeboard.gov.in/Market_Info.aspx',
  'https://coffeeboard.gov.in/ExportInfo.aspx',
  'https://coffeeboard.gov.in/Exporter.aspx',
];

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ acceptDownloads: true });
  const page = await ctx.newPage();
  for (const url of PAGES) {
    const name = url.split('/').pop();
    try {
      await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 });
    } catch (e) { console.log('load fail', url, e.message.slice(0, 80)); continue; }
    fs.writeFileSync(path.join(out, name + '.txt'), await page.innerText('body'));
    const n = (await page.$$('a[href^="javascript:__doPostBack"]')).length;
    for (let i = 0; i < n; i++) {
      const links = await page.$$('a[href^="javascript:__doPostBack"]');
      if (!links[i]) break;
      try {
        const [dl] = await Promise.all([
          page.waitForEvent('download', { timeout: 20000 }),
          links[i].click(),
        ]);
        const f = path.join(out, `${name}_${i}_${dl.suggestedFilename()}`);
        await dl.saveAs(f);
        console.log('saved', f);
      } catch (e) { console.log('no download from link', i, 'on', name); }
      await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 }).catch(() => {});
    }
  }
  await browser.close();
})();
