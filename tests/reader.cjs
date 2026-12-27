const { chromium } = require('playwright'),
  path = require('node:path'),
  { pathToFileURL } = require('node:url'),
  assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({
    executablePath:
      process.env.CHROME_BIN || 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    headless: true,
    args: ['--disable-background-networking', '--disable-component-update', '--no-first-run'],
  });
  try {
    const ctx = await browser.newContext({ offline: true, viewport: { width: 1340, height: 940 } });
    let ext = [],
      errors = [];
    await ctx.route(/^https?:/, (r) => {
      ext.push(r.request().url());
      r.abort();
    });
    const p = await ctx.newPage();
    p.setDefaultTimeout(3000);
    p.on('pageerror', (e) => errors.push(e.message));
    p.on('console', (m) => {
      if (m.type() === 'error') errors.push(m.text().slice(0, 100));
    });
    await p.goto(pathToFileURL(path.resolve(process.argv[2])).href);
    assert.deepEqual(errors, []);
    assert.equal(await p.locator('#run option').count(), 5);
    await p.screenshot({ path: 'out/preview-v02.png' });

    const click = (sel) => p.locator(sel).first().click();
    const text = (sel) => p.locator(sel).innerText();
    const closed = async () => {
      await p.keyboard.press('Escape');
      assert(!(await p.locator('#drawer').isVisible()));
    };
    const layout = async () =>
      assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    let checks = 0;
    for (const width of [1340, 390]) {
      await p.setViewportSize({ width, height: 844 });
      for (let i = 0; i < 5; i++) {
        await p.selectOption('#run', String(i));
        await layout();
        if (!i) {
          assert.equal(await p.locator('#graph .node').count(), 4);
          assert(await p.locator('#canvas').evaluate((el) => el.scrollWidth === el.clientWidth));
          if (width === 390) await p.screenshot({ path: 'out/phone.png' });
          await click('#plus');
          assert.equal(await text('#fit'), '120%');
          await click('#minus');
          await click('#fit');
          assert.equal(await text('#fit'), '100%');
          await click('#theme');
          assert(await p.locator('html.dark').count());
          if (width === 1340) await p.screenshot({ path: 'out/dark.png', fullPage: true });
          await click('#theme');
        }
        for (const sel of [
          '.bar',
          '.marker',
          '.node',
          '.slice',
          '.tracklabel',
          '#handoff button',
          '#calls button',
          '#highlights button',
        ]) {
          for (const b of await p.locator(sel).all()) {
            await b.click();
            assert((await p.locator('#detail .fact').count()) > 0, sel);
            await closed();
            checks++;
          }
        }
        for (const mode of ['task', 'handoff']) {
          await click('[data-mode="' + mode + '"]');
          for (const g of await p.locator('.network g').all()) {
            await g.focus();
            await p.keyboard.press('Enter');
            assert((await p.locator('#detail .fact').count()) > 0);
            await click('#close');
            checks++;
          }
        }
        await click('[data-mode="task"]');
        if (i === 1) {
          assert((await text('#stats')).includes('38'));
          assert((await text('#calls')).includes('17 / 1'));
        }
        if (i === 4) assert((await text('#quality')).includes('未知'));
        await click('#all');
        await layout();
        for (const b of await p.locator('#decisions button,#cases button').all()) {
          await b.click();
          assert((await p.locator('#detail .fact').count()) > 0);
          await closed();
          checks++;
        }
        if (!i) {
          assert.match(await text('#decisions'), /75%/);
          await click('[data-kind="pending"]');
          await click('#cases button');
          assert.match(await text('#detail'), /同一时刻 · model.failed/);
          if (width === 1340) await p.screenshot({ path: 'out/evidence.png' });
          await click('#detail .primary');
          await click('[data-kind="keep"]');
          assert.equal(await p.locator('#cases button').count(), 1);
          await click('#cases button');
          await p.getByText('忽略', { exact: true }).click();
          await click('[data-kind="skip"]');
          await click('#cases button');
          await p.getByText('撤销标记', { exact: true }).click();
          await click('[data-kind="all"]');
          assert.equal(await p.locator('#cases button').count(), 4);
        }
        await click('[data-view=events]');
        await layout();
        await p.fill('#filter', 'no_such_record');
        assert(await p.locator('#none').isVisible());
        await click('#reset');
        if (!i) assert.equal(await p.locator('#rows tr').count(), 71);
        await click('[data-view=home]');
        if (!i) {
          await click('.que.bar');
          await click('#detail .text');
          assert.equal(await p.locator('#rows tr').count(), 2);
          assert.match(await text('#rows'), /e27/);
          assert.match(await text('#rows'), /e31/);
          await click('#reset');
          await click('[data-view=home]');
          await click('#focus button');
          assert.equal(await p.locator('.selected').count(), 0);
        }
      }
    }
    await p.selectOption('#run', '0');
    await click('#highlights .item');
    await click('#detail .primary');
    await p.selectOption('#run', '1');
    await p.selectOption('#run', '0');
    assert.equal(await text('#pending'), '3');
    const download = p.waitForEvent('download');
    await click('#export');
    const out = JSON.parse(require('node:fs').readFileSync(await (await download).path(), 'utf8'));
    assert.equal(out.snapshots.length, 5);
    assert.equal(out.snapshots[0].points[0].review, 'keep');
    assert.deepEqual(Object.keys(out.snapshots[0].points[0]).sort(), [
      'anchor',
      'evidence',
      'review',
      'rule',
    ]);
    // Restoring an index is atomic. Neither a wrong digest nor an incompatible
    // point at the end of a file may apply an earlier mark.
    await p.reload();
    await click('[data-view=review]');
    assert.equal(await text('#pending'), '4');
    const restore = async (data, pattern) => {
      await p.locator('#review-file').setInputFiles({
        name: 'review.json',
        mimeType: 'application/json',
        buffer: Buffer.from(JSON.stringify(data)),
      });
      await p.locator('#review-status').filter({ hasText: pattern }).waitFor();
    };
    const bad = structuredClone(out);
    bad.snapshots.at(-1).digest = 'wrong';
    await restore(bad, /无法导入/);
    assert.equal(await text('#pending'), '4');
    await restore(out, /新增 1/);
    assert.equal(await text('#pending'), '3');
    const conflicting = structuredClone(out);
    conflicting.snapshots[0].points[0].review = 'skip';
    await restore(conflicting, /冲突/);
    assert.equal(await text('[data-kind=keep]'), '已保留 1');
    await click('#report-lang');
    assert.equal(await text('#pending'), '3');
    await restore(out, /New marks added · 0/);
    assert.deepEqual(errors, []);
    assert.deepEqual(ext, []);
    console.log(
      'PASS',
      checks,
      'evidence checks across 5 runs, 2 widths, theme, review, search, download, no external HTTP',
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.log(e.message.slice(0, 700));
  process.exitCode = 1;
});
