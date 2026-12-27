const assert = require('node:assert/strict');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({
    executablePath:
      process.env.CHROME_BIN || 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    args: ['--disable-background-networking', '--no-first-run'],
  });
  try {
    const context = await browser.newContext({
      offline: true,
      viewport: { width: 1340, height: 950 },
    });
    const requests = [];
    const errors = [];
    await context.route(/^https?:/, (route) => {
      requests.push(route.request().url());
      return route.abort();
    });
    const page = await context.newPage();
    page.setDefaultTimeout(3500);
    page.on('pageerror', (error) => errors.push(error.message));
    page.on('console', (message) => {
      if (message.type() === 'error') errors.push(message.text());
    });
    await page.goto(pathToFileURL(path.resolve(process.argv[2])).href);
    const stat = () => page.locator('#public-stats').innerText();
    const click = (selector) => page.locator(selector).first().click();
    const close = () => page.keyboard.press('Escape');
    assert.equal(await page.locator('#run option').count(), 14);
    assert.equal(await page.locator('#run').inputValue(), '0');
    assert.match(await stat(), /28,901/);
    await page.screenshot({ path: 'out/mast-desktop.png' });
    await click('[data-view=schedule]');
    assert.match(await page.locator('#schedule-coverage').innerText(), /缺少完整的任务图/);
    assert.equal(await page.locator('#schedule-path-panel').isVisible(), false);
    await click('[data-view=home]');
    for (const [width, height] of [
      [1340, 950],
      [390, 844],
    ]) {
      await page.setViewportSize({ width, height });
      for (let i = 0; i < 9; i++) {
        await page.selectOption('#run', String(i));
        assert(await page.locator('#public-home').isVisible());
        assert.equal(
          await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
          false,
        );
        assert.equal(
          await page.locator('#public-lanes').evaluate((el) => el.scrollWidth > el.clientWidth),
          false,
        );
        assert.equal(await page.locator('#by-time').isVisible(), i < 3);
        if (i < 3) {
          await click('#by-turn');
          assert.equal(await page.locator('#by-turn').getAttribute('aria-pressed'), 'true');
          await click('#by-time');
          await click('#public-usage button');
          assert.match(await page.locator('#detail').innerText(), /Token/);
          await close();
        } else {
          assert.match(await stat(), /未记录/);
        }
        await click('.public-dot');
        const href = await page.locator('#detail .source-link').first().getAttribute('href');
        assert.match(
          href,
          /^https:\/\/github\.com\/multi-agent-systems-failure-taxonomy\/MAST\/blob\/[a-f0-9]{40}\/traces\//,
        );
        await click('#detail .text');
        assert((await page.locator('#rows tr').count()) >= 1);
        assert.equal(await page.locator('#reset').innerText(), '退出证据筛选');
        await click('#reset');
        await page.fill('#filter', 'no_such_record');
        assert(await page.locator('#none').isVisible());
        await click('[data-view=home]');
        await click('#public-annotation-link');
        if (i >= 6) assert((await page.locator('#public-annotations b').count()) > 0);
        await click('[data-view=home]');
      }
      await page.selectOption('#run', '9');
      assert(await page.locator('#instrumented-home').isVisible());
      assert.equal(await page.locator('#pending').innerText(), '4');
      await click('[data-view=schedule]');
      assert.match(await page.locator('#schedule-stats').innerText(), /10 s/);
      assert.match(await page.locator('#schedule-path').innerText(), /A\s*→\s*C\s*→\s*D/);
      assert.match(await page.locator('#schedule-waits').innerText(), /容量不足 0 ms/);
      assert.equal(
        await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
        false,
      );
      if (width === 1340) await page.screenshot({ path: 'out/schedule-desktop.png' });
      await click('.schedule-task');
      assert.match(await page.locator('#detail').innerText(), /activity.started/);
      await click('#detail .text');
      assert((await page.locator('#rows tr').count()) >= 3);
      await click('[data-view=schedule]');
      await click('#schedule-waits .item');
      assert.match(await page.locator('#detail').innerText(), /e27/);
      await close();
      await click('[data-view=home]');
      await click('.bar.que');
      await click('#detail .text');
      assert.equal(await page.locator('#rows tr').count(), 2);
      await click('[data-view=home]');
    }
    await page.selectOption('#run', '0');
    await page.screenshot({ path: 'out/mast-phone.png', fullPage: true });
    await click('#report-lang');
    const main = page.locator('main');
    for (let i = 0; i < 14; i++) {
      await page.selectOption('#run', String(i));
      for (const tab of ['home', 'schedule', 'review', 'events']) {
        await click('[data-view=' + tab + ']');
        assert.doesNotMatch(await main.innerText(), /[\u3400-\u9fff]/, tab + ' ' + i);
      }
      if (i === 0) {
        assert.match(await page.locator('#rows').innerText(), /Line 67/);
        await page.fill('#filter', 'preprocessing');
        assert.equal(await page.locator('#rows tr').count(), 1);
      }
    }
    await page.selectOption('#run', '9');
    await page.reload();
    assert.equal(await page.inputValue('#run'), '9');
    assert(await page.locator('#events').isVisible());
    assert.deepEqual(errors, []);
    assert.deepEqual(requests, []);
    console.log(
      'PASS 9 public runs and scheduling diagnostics at two widths, trace evidence, annotations, offline',
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
