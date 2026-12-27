const assert = require('node:assert/strict'),
  path = require('node:path'),
  { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
(async () => {
  const browser = await chromium.launch({
    executablePath:
      process.env.CHROME_BIN || 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    args: ['--disable-background-networking', '--no-first-run'],
  });
  try {
    const page = await browser.newPage({ offline: true, viewport: { width: 1440, height: 1100 } });
    const errors = [];
    page.on('pageerror', (err) => {
      console.log(err.message);
      errors.push(err.message);
    });
    page.on('console', (m) => {
      if (m.type() === 'error') errors.push(m.text());
    });
    page.on('request', (req) => {
      if (/^https?:/.test(req.url())) errors.push(req.url());
    });
    page.setDefaultTimeout(4500);
    await page.goto(pathToFileURL(path.resolve(process.argv[2])).href + '#lab');
    const loc = (s) => page.locator(s),
      click = (s) => loc(s).first().click();
    await loc('#lab-tiles').waitFor();
    console.log(
      await loc('#lab')
        .innerText()
        .then((s) => s.slice(0, 620)),
    );
    await page.screenshot({ path: 'out/lab.png', fullPage: true });
    for (const width of [930, 390, 320, 1440]) {
      await page.setViewportSize({ width, height: 920 });
      if (width === 390) await page.screenshot({ path: 'out/lab-small.png', fullPage: true });
      assert(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        'overflow ' + width,
      );
    }
    assert.equal(await loc('.lab-tile').count(), 1024);
    assert.equal(await loc('.lab-op').count(), 100);
    await loc('#lab-case').selectOption({ label: 'FT06' });
    assert.equal(await loc('.lab-op').count(), 36);
    await loc('#lab-seed').selectOption({ label: '种子 29' });
    await loc('#lab-budget').fill('100');
    assert.equal(await loc('.lab-tally strong').nth(1).textContent(), '16');
    await loc('#lab-budget').fill('25');
    await click('#lab-policy button');
    await loc('#lab-mode button').last().click();
    await loc('.lab-tile').nth(513).click();
    assert.match(await loc('#lab-detail').innerText(), /A0514/);
    await click('#lab-detail .text');
    assert.doesNotMatch(await loc('#lab-detail strong').innerText(), /A0514/);
    await loc('#lab-detail input').fill('1024');
    await loc('#lab-detail input').press('Enter');
    await loc('#lab-detail input').blur();
    assert.match(await loc('#lab-detail strong').innerText(), /A1024/);
    await click('.lab-fold summary');
    await click('#lab-pairs button');
    for (const [id, ext] of [
      ['#lab-download', 'csv'],
      ['#lab-json', 'json'],
    ]) {
      const [dl] = await Promise.all([page.waitForEvent('download'), click(id)]);
      const content = require('node:fs').readFileSync(await dl.path(), 'utf8');
      if (ext === 'csv') assert.equal(content.trim().split('\n').length, 33);
      else assert.equal(JSON.parse(content).pair.agents.length, 1024);
    }
    await loc('#lab-dataset').selectOption('1');
    await loc('#lab-group').selectOption('7');
    await loc('.lab-tile').last().click();
    assert.match(await loc('#lab-detail strong').innerText(), /A8192/);
    await loc('#lab-tiles').press('Home');
    assert.match(await loc('#lab-detail strong').innerText(), /A0001/);
    await loc('#lab-tiles').press('ArrowRight');
    assert.match(await loc('#lab-detail strong').innerText(), /A0002/);
    await loc('#lab-tiles').press('End');
    assert.match(await loc('#lab-detail strong').innerText(), /A8192/);
    await click('#theme');
    await page.screenshot({ path: 'out/lab-dark.png', fullPage: true });
    if (await loc('[data-view="home"]').isVisible()) {
      await click('[data-view="home"]');
      await loc('#run').selectOption('9');
      assert(await loc('#export').isVisible());
      await click('#lab-nav');
      assert(!(await loc('#export').isVisible()));
      await click('[data-view="events"]');
      assert(await loc('#export').isVisible());
    }
    await click('.return-home');
    assert.match(new URL(page.url()).pathname, /RESEARCH\.html$/);
    assert.match(await page.title(), /^Swarmlab/);
    assert.deepEqual(errors, []);
    console.log('PASS lab navigation, mobile, budgets, policies, details, plots and downloads');
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
