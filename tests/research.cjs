const assert = require('node:assert/strict'),
  fs = require('node:fs'),
  vm = require('node:vm'),
  path = require('node:path'),
  { pathToFileURL } = require('node:url');
const ctx = vm.createContext({});
for (const f of ['policies', 'capture', 'runs'])
  vm.runInContext(fs.readFileSync('swarmlab/' + f + '.js', 'utf8'), ctx);
const { seedEvidence, replaySchedule, summarizeCapture } = ctx;
const nodes = [
  [[], 3, 6, 50],
  [[], 1, 1, 60],
  [[0], 3, 3, 20],
];
assert.equal(replaySchedule(nodes, 2, 3, [0, 0, 0]).best, null);
assert.equal(replaySchedule(nodes, 1, 1, [0, 1, 0]).best, 60);
assert.equal(replaySchedule(nodes, 1, 6, [1, 0, 0]).best, 20);
for (const w of [
  [0, 0, 0],
  [1, 0, 0],
  [5, 2, 3],
])
  assert.equal(replaySchedule(nodes, 2, 7, w).best, 20);
const data = {
  cases: { a: { optimum: 100 }, b: { optimum: 200 } },
  pairs: Array.from({ length: 6 }, (_, seed) =>
    ['a', 'b'].map((c, i) => ({ case: c, seed, fifo: 500, tail: 500 + (seed + 1) * (i + 1) })),
  ).flat(),
};
const s = seedEvidence(data, (x) => x);
assert.equal(s.n, 6);
assert.equal(s.median, 3.5);
assert.equal(s.p, 0.03125);
assert.equal(String(s.ci), '1,6');
data.pairs.pop();
assert.equal(seedEvidence(data, (x) => x).ci, null);
assert.equal(seedEvidence(data, (x) => 0).p, null);
const trace = [
  1,
  [
    [[], 0, 2, 5, 0, 20, 1],
    [[], 0, 1, 3, 0, null, null],
    [[0, 1], 5, 6, 8, 1, null, null],
  ],
];
const m = summarizeCapture(trace);
assert.equal(m.peak, 2);
assert.equal(m.p95, 2);
assert.equal(m.path, 5);
assert.equal(m.known, 1);
assert.equal(m.tokens, 21);
for (const invalid of [
  [1, []],
  [1, [[[0], 0, 0, 3, 1, 0, 0]]],
  [1, [[[], 0, 0, 3, 1, null, 0]]],
  [1, [[[], 0, 0, 3, 1, 0, 0, 'private']]],
  [1, [trace[1][0], [[0], 1, 4, 6, 0, 0, 0]]],
])
  assert.throws(() => summarizeCapture(invalid));
const big = summarizeCapture([
  1,
  Array.from({ length: 32768 }, (_, i) => [i ? [i - 1] : [], i, i, i + 1, 0, null, null]),
]);
assert.equal(big.path, 32768);
assert.equal(big.peak, 1);
const bins = ctx.occupancy(m);
assert.equal(bins.length, 80);
for (const [j, total] of [
  [2, 4],
  [3, 7],
]) {
  const area = bins.reduce((s, r) => s + (r[1] - r[0]) * r[j], 0);
  assert(Math.abs(area - total) < 1e-10);
}
assert.equal(ctx.runMetrics(m).at(-1), null);
assert(ctx.sameStructure(m, m));
assert(!ctx.sameStructure(m, big));
assert.equal(ctx.occupancy(big).length, 80);
assert.equal(ctx.occupancy(summarizeCapture([1, [[[], 0, 0, 0, 0, null, null]]])).length, 0);
console.log('Replay, inference and capture checks passed');
if (process.argv.includes('--unit')) process.exit(0);
(async () => {
  const browser = await require('playwright').chromium.launch({
    executablePath:
      process.env.CHROME_BIN || 'C:/Program Files/Google/Chrome/Application/chrome.exe',
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1360, height: 920 } });
    const problems = [];
    page.on('pageerror', (e) => problems.push(e.message));
    page.on('request', (r) => {
      if (/^https?:/.test(r.url())) problems.push(r.url());
    });
    page.setDefaultTimeout(4000);
    const home = pathToFileURL(path.resolve('RESEARCH.html')).href + '?lang=en&theme=light';
    await page.goto(home);
    await page.click('#sample-capture');
    assert.match(await page.innerText('#capture-results'), /4 \/ 3/);
    const upload = (data) =>
      page.setInputFiles('#capture-file', {
        name: 'local.json',
        mimeType: 'application/json',
        buffer: Buffer.from(JSON.stringify(data)),
      });
    await upload(trace);
    await page
      .getByText(/3 \/ 2/)
      .first()
      .waitFor();
    await page.click('#lang');
    assert.match(await page.innerText('#capture-results'), /并发峰值/);
    await page.click('#lang');
    await upload([1, []]);
    await page.getByText(/Invalid capture/).waitFor();
    await page.click('[data-tab=runs]');
    assert.match(await page.innerText('.run-report'), /Add another/);
    await page.click('#clear-runs');
    await page.click('#demo-runs');
    assert.equal(await page.locator('.run-card svg').count(), 2);
    assert.match(await page.innerText('.run-report'), /dependencies match/);
    await page.screenshot({ path: 'out/my-runs.png' });
    for (const width of [320, 375, 820, 1360]) {
      await page.setViewportSize({ width, height: 920 });
      assert(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        'runs overflow ' + width,
      );
    }
    await page.click('#lang');
    assert.match(await page.innerText('.run-report'), /等待 P95/);
    await page.click('#lang');
    const attach = async (i, data) =>
      page.setInputFiles('#run-file-' + i, {
        name: 'private-local-name.json',
        mimeType: 'application/json',
        buffer: Buffer.from(JSON.stringify(data)),
      });
    await attach(0, trace);
    await page.getByText(/Deltas hidden/).waitFor();
    await attach(1, trace);
    await page.getByText(/dependencies match/).waitFor();
    await attach(1, [1, []]);
    await page.getByText(/Existing data retained/).waitFor();
    assert.equal(await page.locator('.run-card svg').count(), 2);
    for (const [selector, lines] of [
      ['#summary-csv', 11],
      ['[data-bins="0"]', 81],
      ['[data-tasks="1"]', 4],
    ]) {
      const [dl] = await Promise.all([page.waitForEvent('download'), page.click(selector)]);
      const content = fs.readFileSync(await dl.path(), 'utf8');
      assert.equal(content.trim().split(/\r?\n/).length, lines);
      assert.doesNotMatch(content, /private-local-name|NaN|undefined/);
      if (lines === 11) assert.match(content, /elapsed_us,8,8,0,1,local,local/);
    }
    await page.click('[data-clear="1"]');
    await page.click('#clear-runs');
    await page.waitForSelector('#demo-runs');
    await page.click('[data-tab=study]');
    await page.click('a[href*="compare=1"]');
    await page.waitForSelector('#strategy[open]');
    await page.locator('#strategy input').first().fill('10');
    await page.reload();
    assert(
      await page
        .locator('#strategy')
        .evaluate((el) => el.offsetWidth > el.parentElement.offsetWidth * 0.95),
    );
    await page.locator('#replay-budget').fill('15');
    assert.equal(await page.inputValue('#lab-budget'), '15');
    assert.equal(await page.locator('#strategy input').first().inputValue(), '10');
    for (const width of [320, 390, 840, 1360]) {
      await page.setViewportSize({ width, height: 940 });
      assert(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        'overflow ' + width,
      );
    }
    await page.locator('#lab-budget').fill('100');
    const values = await page.locator('#strategy tbody tr td:nth-child(4)').allTextContents();
    assert.equal(values.length, 4);
    assert.equal(new Set(values).size, 1);
    for (const name of ['Figure SVG', 'Replay CSV', 'Seeds CSV']) {
      const [dl] = await Promise.all([
        page.waitForEvent('download'),
        page.getByText(name, { exact: true }).click(),
      ]);
      const content = fs.readFileSync(await dl.path(), 'utf8');
      assert(content.length > 100);
      assert(!content.includes('undefined'));
    }
    assert.deepEqual(problems, []);
    console.log('Offline upload, language, exports, layout and deep links passed');
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
