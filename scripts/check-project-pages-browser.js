'use strict';

// Run against a locally composed Pages directory. No website or account access.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

(async () => {
  const site = path.resolve(process.argv[2]);
  const screenshots = path.resolve(process.argv[3]);
  fs.mkdirSync(screenshots, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  try {
    for (const [label, viewport] of [['desktop', { width: 1440, height: 1000 }], ['mobile', { width: 390, height: 844 }]]) {
      const page = await browser.newPage({ viewport, deviceScaleFactor: 1 });
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      for (const file of ['index.html','results.html','tdd-evals.html','methodology.html','jev.html','promptfoo.html']) {
        await page.goto(pathToFileURL(path.join(site,file)).href);
        assert.equal(await page.locator('h1').count(), 1, file);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 2);
        assert.equal(overflow, false, label + ' ' + file + ' page has horizontal overflow');
        if (file === 'results.html') {
          await page.getByRole('button', { name: 'Copilot', exact: true }).click();
          assert.equal(await page.locator('[data-panel="Copilot"]').isVisible(), true);
          assert.equal(await page.locator('[data-panel="all"]').isVisible(), false);
          await page.getByRole('button', { name: 'Codex', exact: true }).click();
          assert.equal(await page.locator('[data-panel="Codex"]').isVisible(), true);
          await page.getByRole('button', { name: 'Both platforms', exact: true }).click();
          assert.equal(await page.locator('[data-panel="all"]').isVisible(), true);
        }
        await page.screenshot({ path: path.join(screenshots, label+'-'+file.replace('.html','.png')), fullPage: true });
      }
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
