// A closed, numeric file format. Do not render file names or raw input.
function summarizeCapture(data) {
  const ok = (v) => {
    if (!v) throw new Error('invalid_capture');
  };
  const uint = (n) => Number.isSafeInteger(n) && n >= 0;
  ok(Array.isArray(data) && data.length === 2 && data[0] === 1);
  const rows = data[1],
    times = [],
    wait = [],
    span = [];
  ok(Array.isArray(rows) && rows.length > 0 && rows.length <= 32768);
  let edges = 0,
    failures = 0,
    tokens = 0,
    known = 0,
    busy = 0,
    end = 0;
  rows.forEach((row, i) => {
    ok(Array.isArray(row) && row.length === 7);
    const [ps, r, s, e, f, a, b] = row;
    ok(Array.isArray(ps) && (edges += ps.length) <= 262144 && new Set(ps).size === ps.length);
    ok(
      [r, s, e].every(uint) &&
        r <= s &&
        s <= e &&
        e <= 2592000000000 &&
        (!i || rows[i - 1][1] <= r),
    );
    ok(f === 0 || f === 1);
    failures += f;
    let base = 0;
    for (const id of ps) {
      ok(uint(id) && id < i && rows[id][3] <= r);
      base = Math.max(base, span[id]);
    }
    span.push(base + e - s);
    ok((a === null && b === null) || [a, b].every((n) => uint(n) && n <= 1e9));
    if (a !== null) {
      known++;
      tokens += a + b;
    }
    wait.push(s - r);
    busy += e - s;
    end = Math.max(end, e);
    if (e > s) times.push([s, 1], [e, -1]);
  });
  let live = 0,
    peak = 0;
  for (const [at, delta] of times.sort((a, b) => a[0] - b[0] || a[1] - b[1])) {
    live += delta;
    peak = Math.max(peak, live);
  }
  wait.sort((a, b) => a - b);
  return {
    rows,
    edges,
    failures,
    tokens,
    known,
    peak,
    wall: end - rows[0][1],
    busy,
    path: Math.max(...span),
    p95: wait[Math.ceil(0.95 * rows.length) - 1],
  };
}
let imported = null,
  importSequence = 0;
function captureWidget() {
  const box = document.createElement('section');
  box.id = 'importer';
  box.innerHTML =
    '<div class="row"><h2>' +
    t('分析自己的运行', 'Analyze your run') +
    '</h2><input id="capture-file" type="file" accept=".json" aria-label="' +
    t('导入采集文件', 'Import capture') +
    '"><button id="sample-capture">' +
    t('试用团队样例', 'Try team sample') +
    '</button></div><p>' +
    t(
      '用 swarmlab.capture 记录就绪、执行和依赖。仅在当前页处理，刷新即清除。支持单进程，最多 32,768 个任务，8 MiB。',
      'Record readiness, service and dependencies with swarmlab.capture. Files stay in this tab until reload. Single process, up to 32,768 tasks and 8 MiB.',
    ) +
    '</p><div id="capture-results" role="status"></div>';
  root.append(box);
  function draw() {
    const target = $('#capture-results');
    if (!imported) {
      target.textContent = '';
      return;
    }
    if (imported.error) {
      target.textContent = t(
        '文件不符合采集格式或超出限制，未导入。',
        'Invalid capture or size limit exceeded. Nothing imported.',
      );
      return;
    }
    const { rows, peak, path, wall, p95, failures, edges, known, tokens, busy, sample } = imported;
    const ms = (n) => num(n / 1000) + ' ms';
    target.innerHTML =
      '<strong>' +
      (sample
        ? t('上方团队样例 · 用量未分摊', 'Team sample above · no per-task usage')
        : t('本地文件', 'Local capture')) +
      '</strong>' +
      cards([
        [
          t('任务 / 依赖', 'Tasks / edges'),
          rows.length + ' / ' + edges,
          failures + t(' 个任务异常退出', ' failed tasks'),
        ],
        [
          t('并发峰值', 'Peak concurrency'),
          peak,
          t('平均并发 ', 'Mean concurrency ') + (wall ? num(busy / wall) : '—'),
        ],
        [t('排队 P95', 'Queue p95'), ms(p95), t('从就绪到开始', 'Ready to start')],
        [t('最长服务路径', 'Longest service path'), ms(path), t('总历时 ', 'Elapsed ') + ms(wall)],
      ]) +
      '<div class="row"><span>Tokens · ' +
      (known ? num(tokens) : '—') +
      ' (' +
      known +
      '/' +
      rows.length +
      t(' 个任务有记录', ' tasks reporting') +
      ')</span><button id="capture-csv">' +
      t('下载任务 CSV', 'Task CSV') +
      '</button><button id="capture-clear">' +
      t('清除', 'Clear') +
      '</button></div>';
    $('#capture-csv').onclick = () =>
      csv(
        'tasks',
        [
          'id',
          'parent_ids',
          'ready_us',
          'start_us',
          'end_us',
          'failed',
          'input_tokens',
          'output_tokens',
          'wait_us',
        ],
        rows.map(([ps, r, s, e, ...rest], i) => [i, ps.join('|'), r, s, e, ...rest, s - r]),
      );
    $('#capture-clear').onclick = () => {
      importSequence++;
      imported = null;
      draw();
    };
  }
  $('#sample-capture').onclick = () => {
    importSequence++;
    const lanes = db.teams[index].lanes;
    const tasks = roles.map((k) => [
      k === 'choose' ? [0, 1, 2] : [],
      ...lanes[k],
      db.teams[index].orders[k] ? 0 : 1,
      null,
      null,
    ]);
    const ids = [0, 1, 2].sort((a, b) => tasks[a][1] - tasks[b][1]);
    imported = {
      ...summarizeCapture([1, [...ids.map((i) => tasks[i]), tasks[3]]]),
      sample: true,
      index,
    };
    draw();
  };
  $('#capture-file').onchange = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    e.target.value = '';
    const seq = ++importSequence;
    try {
      if (file.size > 8388608) throw new Error('size');
      const raw = await file.text();
      if (seq !== importSequence) return;
      imported = summarizeCapture(JSON.parse(raw));
    } catch {
      if (seq !== importSequence) return;
      imported = { error: true };
    }
    if (tab === 'team') draw();
  };
  if (imported?.sample && imported.index !== index) imported = null;
  draw();
}
