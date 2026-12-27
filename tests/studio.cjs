const assert = require('node:assert/strict'),
  { chromium } = require('playwright'),
  fs = require('node:fs'),
  crypto = require('node:crypto'),
  path = require('node:path'),
  { pathToFileURL } = require('node:url'),
  { spawn } = require('node:child_process');
(async () => {
  const browser = await chromium.launch({
    executablePath:
      process.env.CHROME_BIN || 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    args: ['--disable-background-networking', '--no-first-run'],
  });
  let server;
  try {
    const page = await browser.newPage({ viewport: { width: 1360, height: 948 } });
    let errors = [];
    page.on('pageerror', (e) => {
      errors.push(e.message);
      console.error(e.message);
    });
    page.on('console', (e) => {
      if (e.type() === 'error') errors.push(e.text());
    });
    page.on('request', (r) => {
      if (/^https?:/.test(r.url()) && !r.url().startsWith('http://127.0.0.1:'))
        errors.push(r.url());
    });
    page.setDefaultTimeout(6500);
    fs.mkdirSync('out', { recursive: true });
    await page.goto(pathToFileURL(path.resolve('RESEARCH.html')).href);
    assert.match(await page.title(), /^Swarmlab/);
    const body = () => page.locator('body').innerText();
    assert.match(await body(), /总损失 31/);
    await page.click('#lang');
    assert.equal(await page.locator('html').getAttribute('lang'), 'en');
    assert.match(await body(), /Total loss 31/);
    await page.click('[data-tab=scale]');
    assert.match(await body(), /How does coordination scale/);
    await page.selectOption('#scale-size', '512');
    await page.selectOption('#scale-deadline', '500');
    await page.selectOption('#scale-size', '4096');
    await page.screenshot({ path: 'out/scale-preview.png', fullPage: true });
    await page.selectOption('#scale-size', '512');
    await page.locator('details summary').click();
    assert.equal(await page.locator('details tbody tr').count(), 16);
    await page.click('#lang');
    assert.equal(await page.inputValue('#scale-size'), '512');
    assert.equal(await page.inputValue('#scale-deadline'), '500');
    assert.match(await body(), /协作如何随规模变化/);
    await page.click('[data-tab=team]');
    await page.goBack();
    assert.equal(await page.inputValue('#scale-size'), '512');
    assert.equal(await page.inputValue('#scale-deadline'), '500');
    await page.goForward();
    await page.locator('#teamcsv').waitFor();
    await page.screenshot({ path: 'out/preview.png', fullPage: true });
    await page.click('[data-team="1"]');
    assert.match(await body(), /全局最优排列之一/);
    await page.click('a[data-swarm-page][href*="TEAM.html"]');
    assert.match(await page.title(), /^Swarmlab/);
    assert.equal(await page.inputValue('#run'), '1');
    await page.click('.return-home');
    assert.match(new URL(page.url()).pathname, /RESEARCH\.html$/);
    await page.click('[data-team="1"]');
    const download = async (id) => {
      const [dl] = await Promise.all([page.waitForEvent('download'), page.click(id)]);
      return fs.readFileSync(await dl.path());
    };
    assert.match((await download('#teamcsv')).toString(), /ready_us/);
    await page.click('[data-tab=study]');
    assert.equal(await page.locator('tbody tr').count(), 16);
    await page.click('[data-case="2"]');
    assert.equal(await page.locator('tbody tr').count(), 4);
    assert.equal(await page.locator('.metrics strong').nth(1).innerText(), '4 / 4');
    assert.equal((await download('#filtered-pairs')).toString().trim().split(/\r?\n/).length, 5);
    await page.reload();
    assert.equal(await page.locator('tbody tr').count(), 4);
    await page.click('#lang');
    assert.doesNotMatch(await page.innerText('#content'), /[\u3400-\u9fff]/);
    await page.locator('.pair-link').nth(2).click();
    await page.locator('#lab-budget').waitFor();
    assert.equal(await page.inputValue('#lab-dataset'), '1');
    assert.equal(await page.innerText('#lab-case option:checked'), 'LA16');
    assert.equal(await page.innerText('#lab-seed option:checked'), 'Seed 107');
    assert.match(await page.innerText('#lab-comparison'), /409\s+446/);
    assert.equal(await page.inputValue('#lab-budget'), '25');
    await page.fill('#lab-budget', '1');
    assert.match(await page.innerText('#lab-comparison'), /First commit at/);
    assert(await page.isDisabled('#lab-at-cap'));
    assert.match(await page.innerText('#lab-commit'), /After cap/);
    await page.click('#lab-primary');
    assert.equal(await page.inputValue('#lab-budget'), '25');
    await page.locator('#lab-policy button').first().click();
    await page.locator('#lab-mode button').last().click();
    await page.click('#lab-at-cap');
    assert.match(await page.innerText('#lab-commit'), /Within cap/);
    const agent = await page.innerText('#lab-detail strong');
    await page.reload();
    assert.equal(await page.innerText('#lab-detail strong'), agent);
    assert.equal(await page.innerText('#lab-policy [aria-pressed=true]'), 'FIFO');
    assert.equal(await page.innerText('#lab-mode [aria-pressed=true]'), 'Gain');
    await page.click('#report-lang');
    await page.click('.return-home');
    assert.equal(await page.locator('tbody tr').count(), 4);
    assert.equal(await page.inputValue('#archive'), 'demo1');
    assert.equal(await page.locator('html').getAttribute('lang'), 'zh-CN');
    assert.equal((await download('#pairs')).toString().trim().split(/\r?\n/).length, 17);
    await page.selectOption('#archive', 'demo0');
    assert.match(await body(), /-0.26/);
    const checkDigest = async () =>
      assert.equal(
        crypto
          .createHash('sha256')
          .update(await download('#doc'))
          .digest('hex'),
        await page.innerText('code'),
      );
    await checkDigest();
    await page.setViewportSize({ width: 375, height: 780 });
    for (const key of ['study', 'new', 'scale', 'team']) {
      await page.click('header [data-tab=' + key + ']');
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), key);
    }
    await page.addInitScript(() => {
      Object.defineProperty(window, 'localStorage', {
        get() {
          throw new Error('Storage disabled');
        },
      });
    });
    await page.goto(pathToFileURL(path.resolve('RESEARCH.html')).href);
    await page.click('#lang');
    await page.click('#theme');
    await page.click('a[data-i18n=jobshop]');
    await page.getByRole('heading', { name: 'Scheduling Lab', exact: true }).waitFor();
    assert.equal(new URL(page.url()).searchParams.get('lang'), 'en');
    assert.equal(await page.locator('html').getAttribute('lang'), 'en');
    assert.match(await page.locator('#lab h1').innerText(), /Scheduling Lab/);
    assert.match(await page.locator('html').getAttribute('class'), /dark/);
    assert.doesNotMatch(await page.locator('#lab').innerText(), /[\u3400-\u9fff]/);
    await page.setViewportSize({ width: 1360, height: 950 });
    await page.screenshot({ path: 'out/lab-english-dark.png' });
    await page.selectOption('#lab-dataset', '1');
    await page.locator('#lab-budget').fill('68');
    await page.click('#report-lang');
    assert.match(await page.locator('#lab h1').innerText(), /调度实验台/);
    assert.equal(await page.inputValue('#lab-dataset'), '1');
    assert.equal(await page.inputValue('#lab-budget'), '68');
    await page.click('#report-lang');
    assert.equal(await page.inputValue('#lab-budget'), '68');
    await page.click('.return-home');
    await page.getByRole('heading', { name: 'Did the team choose the best proposal?' }).waitFor();
    assert.equal(await page.locator('html').getAttribute('lang'), 'en');
    assert.match(await body(), /Total loss 31/);
    await page.click('a[data-i18n=traces]');
    await page.getByRole('button', { name: 'Overview', exact: true }).waitFor();
    assert.equal(await page.locator('html').getAttribute('lang'), 'en');
    await page.setViewportSize({ width: 375, height: 780 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.click('[data-view=events]');
    await page.fill('#filter', 'assistant');
    await page.click('#report-lang');
    assert.equal(await page.inputValue('#filter'), 'assistant');
    await page.click('#report-lang');
    await page.click('.return-home');
    assert.match(await body(), /Total loss 31/);

    server = spawn(
      process.env.PYTHON || 'python',
      [
        '-B',
        '-c',
        "from swarmlab.studio import *; import tempfile; app=server(Path(tempfile.mkdtemp(dir='out')));print('http://'+app.host+'/',flush=True);app.serve_forever()",
      ],
      { windowsHide: true },
    );
    server.stderr.pipe(process.stderr);
    let url = await new Promise((resolve, reject) => {
      server.stdout.once('data', (b) => resolve(b.toString().trim()));
      server.on('error', reject);
      server.on('exit', () => reject(Error('server exited')));
    });
    await page.setViewportSize({ width: 1320, height: 900 });
    await page.goto(url);
    await page.click('header a[data-i18n="jobshop"]');
    assert.match(new URL(page.url()).pathname, /LAB\.html$/);
    await page.click('.swarm-brand');
    assert.equal(new URL(page.url()).pathname, '/RESEARCH.html');
    await page.click('[data-tab=new]');
    await page.fill('#seeds', '3,3');
    assert(await page.isDisabled('#freeze'));
    assert.match(await page.innerText('#estimate'), /种子重复/);
    await page.fill('#seeds', '9');
    await page.click('#lang');
    assert.equal(await page.inputValue('#seeds'), '9');
    assert.match(await body(), /New scheduling study/);
    await page.click('#lang');
    const large = process.env.SWARMLAB_LARGE_SMOKE === '1';
    if (large) await page.uncheck('input[value=ft10]');
    await page.selectOption('#agents', large ? '1024' : '16');
    await page.fill('#budget', '100');
    await page.getByText(/完整搜索时/).waitFor();
    if (!large) {
      await page.fill('#budget', '1');
      await page.locator('#use-minimum').waitFor();
      assert.match(await page.innerText('#preflight'), /0 \/ 2/);
      await page.screenshot({ path: 'out/preflight.png', fullPage: true });
      await page.click('#use-minimum');
      assert(+(await page.inputValue('#budget')) > 1);
      await page.getByText(/预算内可比较 2 \/ 2/).waitFor();
    }
    await page.fill('#budget', '37');
    await page.click('#freeze');
    await page.waitForSelector('#run');
    const id = await page.inputValue('#archive');
    assert.match(id, /^[0-9a-f]{16}$/);
    await page.reload();
    await page.waitForSelector('#run');
    assert.equal(await page.inputValue('#archive'), id);
    await checkDigest();
    await page.click('#run');
    await page.waitForSelector('#pairs', { timeout: 60000 });
    assert.equal(await page.locator('tbody tr').count(), large ? 1 : 2);
    const archive = await download('a[download]');
    assert.equal(archive.subarray(0, 2).toString(), 'PK');
    if (large) {
      fs.writeFileSync('out/studio-1024.zip', archive);
      fs.writeFileSync('out/studio-1024.sha256', await page.innerText('code'));
    }
    const protocolSha = await page.innerText('code');
    await page.click('#lang');
    await page.locator('.pair-link').last().click({ timeout: 60000 });
    await page.locator('#lab-budget').waitFor({ timeout: 60000 });
    assert.equal(await page.inputValue('#lab-budget'), '37');
    assert.equal(await page.locator('.lab-tile').count(), large ? 1024 : 16);
    assert.equal(await page.innerText('#lab-case option:checked'), large ? 'FT06' : 'FT10');
    let data = JSON.parse(await download('#lab-json'));
    assert.equal(data.protocol_sha256, protocolSha);
    assert.equal(data.archive_sha256, crypto.createHash('sha256').update(archive).digest('hex'));
    assert.equal(data.analysis_scope, 'primary');
    await page.fill('#lab-budget', '53');
    const exported = (await download('#lab-download')).toString().trim().split(/\r?\n/);
    assert.equal(exported.length, large ? 3 : 5);
    assert(
      exported
        .slice(1)
        .every((line) => line.endsWith(',exploratory') && line.includes(protocolSha)),
    );
    await page.click('.return-home');
    await page.waitForSelector('#pairs');
    assert.equal(await page.inputValue('#archive'), id);
    assert.equal(await page.innerText('code'), protocolSha);
    assert.equal(await page.locator('html').getAttribute('lang'), 'en');
    assert.deepEqual(errors, []);
    console.log('offline, narrow, linked reports, creation, protocol hash, collection, ZIP OK');
  } finally {
    if (server) server.kill();
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
