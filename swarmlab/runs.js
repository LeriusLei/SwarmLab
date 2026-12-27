// Integrate half-open intervals over equal elapsed-time bins. Values are
// time-weighted counts, including tasks shorter than a chart pixel.
function occupancy(run, bins = 80) {
  const first = run.rows[0][1];
  if (!run.wall) return [];
  const out = Array.from({ length: bins }, (_, i) => [
    (i * run.wall) / bins,
    ((i + 1) * run.wall) / bins,
    0,
    0,
  ]);
  function apply(a, b, j) {
    if (a === b) return;
    const start = (a - first) * bins,
      end = (b - first) * bins;
    for (let k = Math.floor(start / run.wall); k < bins && k * run.wall < end; k++) {
      out[k][j] += (Math.min(end, (k + 1) * run.wall) - Math.max(start, k * run.wall)) / run.wall;
    }
  }
  for (const [, r, s, e] of run.rows) {
    apply(r, s, 2);
    apply(s, e, 3);
  }
  return out;
}
function sameStructure(a, b) {
  return (
    a.rows.length === b.rows.length &&
    a.rows.every(([ps], i) => {
      const qs = b.rows[i][0];
      if (ps.length !== qs.length) return false;
      const refs = new Set(qs);
      return ps.every((id) => refs.has(id));
    })
  );
}
function runMetrics(run) {
  const coverage = run.known / run.rows.length;
  return [
    run.rows.length,
    run.edges,
    run.wall,
    run.p95,
    run.path,
    run.peak,
    run.wall ? run.busy / run.wall : null,
    run.failures,
    coverage,
    coverage === 1 ? run.tokens : null,
  ];
}
let alternate = null,
  alternateSeq = 0,
  runIssue = '';
function describeRun(r) {
  return !r
    ? t('未导入', 'Empty')
    : r.sample
      ? r.index
        ? t('规则样例', 'Rule sample')
        : t('DeepSeek 实测', 'DeepSeek sample')
      : t('本地文件', 'Local capture');
}
function drawLoad(series, maximum) {
  if (!series.length)
    return '<p>' + t('记录时长为零，无法分段。', 'Zero duration. No time bins available.') + '</p>';
  const path = (j) =>
    'M0 130 ' +
    series.map((r, i) => 'H' + i * 8 + 'V' + (130 - (120 * r[j]) / maximum).toFixed(3)).join(' ') +
    'H640 V130 Z';
  return `<svg role="img" aria-label="${t('各时间段的平均排队和执行任务数', 'Mean queue and service counts by interval')}" viewBox="0 0 640 135"><path d="M0 10H640 M0 70H640 M0 130H640" stroke="var(--border)" stroke-dasharray="5 4"/>${[2, 3].map((j) => `<path d="${path(j)}" fill="${j === 2 ? '#d89316' : '#148b7a'}" fill-opacity=".27" stroke="${j === 2 ? '#d89316' : '#148b7a'}" stroke-width="2"/>`).join('')}</svg>`;
}
function captureSample(i) {
  const team = db.teams[i];
  const tasks = roles.map((k) => [
    k === 'choose' ? [0, 1, 2] : [],
    ...team.lanes[k],
    team.orders[k] ? 0 : 1,
    null,
    null,
  ]);
  const ids = [0, 1, 2].sort((a, b) => tasks[a][1] - tasks[b][1]);
  return {
    ...summarizeCapture([1, [...ids.map((j) => tasks[j]), tasks[3]]]),
    sample: true,
    index: i,
  };
}
async function readCapture(file) {
  if (file.size > 8388608) throw new Error('size');
  return summarizeCapture(JSON.parse(await file.text()));
}
function renderRuns() {
  const runs = [imported, alternate];
  const both = runs.every(Boolean);
  const series = runs.map((r) => (r ? occupancy(r) : []));
  const maximum = Math.max(1, Math.ceil(Math.max(...series.flat().flatMap((r) => r.slice(2)))));
  const name = (i) => (i ? 'B' : 'A');
  const examples = !runs.some(Boolean);
  root.innerHTML =
    head(
      t('运行分析', 'RUN ANALYSIS'),
      t('时间花在执行还是等待？', 'Where did the time go?'),
      examples
        ? '<button class="primary" id="demo-runs">' +
            t('试用两份样例', 'Try both samples') +
            '</button>'
        : '<div class="actions"><button id="clear-runs">' +
            t('全部清空', 'Clear all') +
            '</button><button class="primary" id="summary-csv">' +
            t('导出对照 CSV ↓', 'Summary CSV ↓') +
            '</button></div>',
    ) +
    '<p class="sub">' +
    t(
      '导入一到两份 swarmlab.capture 文件。仅在当前页面处理，每份上限 8 MiB，刷新后清除。',
      'Load one or two swarmlab.capture files, up to 8 MiB each. Data stays in this tab and clears on reload.',
    ) +
    '</p>' +
    '<div role="status" id="run-issue"></div><div class="run-grid">' +
    runs
      .map(
        (r, i) => `
 <section class="run-card">
 <div class="row"><h2><b>${name(i)}</b>${describeRun(r)}</h2><div class="actions">
 <input type="file" accept=".json" hidden id="run-file-${i}" aria-label="${name(i)} JSON"><button data-pick="${i}">${r ? t('更换文件', 'Replace') : t('选择文件', 'Choose file')}</button>${r ? '<button data-clear="' + i + '">' + t('清除', 'Clear') + '</button>' : ''}</div></div>
 ${
   !r
     ? `<button class="drop-run" data-pick="${i}"><strong>${t('拖入 JSON 文件', 'Drop a JSON file here')}</strong><small>${i ? t('可选，添加对照运行', 'Optional comparison run') : t('基准运行', 'Baseline run')}</small></button>`
     : `
 <div class="row run-head"><strong>${num(r.wall / 1000, 3)} ms</strong><span>${num(r.rows.length)} ${t('个任务', 'tasks')} · ${num(r.failures)} ${t('次失败', r.failures === 1 ? 'failure' : 'failures')}</span></div>
 <div class="row"><div class="legend"><span class="swatch wait"></span>${t('等待', 'Waiting')}<span class="swatch active"></span>${t('执行', 'Running')}</div><small>0 – ${num(maximum)} ${t('个任务', 'tasks')}</small></div>
 ${drawLoad(series[i], maximum)}
 <div class="row"><small>0 ms</small><small>${num(r.wall / 1000, 3)} ms</small></div>
 <div class="row run-tools"><button data-tasks="${i}">${t('任务 CSV ↓', 'Tasks CSV ↓')}</button>${r.wall ? '<button data-bins="' + i + '">' + t('时序 CSV ↓', 'Timeline CSV ↓') + '</button>' : ''}</div>`
 }
 </section>`,
      )
      .join('') +
    '</div>';
  if (runIssue)
    $('#run-issue').textContent = t(
      '文件无效或超出上限，原数据已保留。',
      'Invalid capture or size limit exceeded. Existing data retained.',
    );
  function update(i, r) {
    if (i) {
      alternateSeq++;
      alternate = r;
    } else {
      importSequence++;
      imported = r;
      captureError = false;
    }
    runIssue = '';
    renderRuns();
  }
  async function load(i, file) {
    if (!file) return;
    const seq = i ? ++alternateSeq : ++importSequence;
    let value;
    try {
      value = await readCapture(file);
    } catch {}
    if (seq !== (i ? alternateSeq : importSequence)) return;
    if (value) {
      if (i) alternate = value;
      else {
        imported = value;
        captureError = false;
      }
      runIssue = '';
    } else runIssue = 'invalid';
    if (tab === 'runs') renderRuns();
    else if (tab === 'team') renderTeam();
  }
  for (const [i, el] of [...root.querySelectorAll('.run-card')].entries()) {
    const input = $('#run-file-' + i);
    input.onchange = () => load(i, input.files[0]);
    el.querySelectorAll('[data-pick]').forEach((b) => (b.onclick = () => input.click()));
    el.ondragover = (e) => {
      e.preventDefault();
      el.classList.add('hover');
    };
    el.ondragleave = () => el.classList.remove('hover');
    el.ondrop = (e) => {
      e.preventDefault();
      el.classList.remove('hover');
      if (e.dataTransfer.files.length === 1) load(i, e.dataTransfer.files[0]);
      else {
        runIssue = 'invalid';
        renderRuns();
      }
    };
    if (runs[i]) {
      el.querySelector('[data-clear]').onclick = () => update(i, null);
      el.querySelector('[data-tasks]').onclick = () => taskCsv(runs[i].rows, 'tasks-' + name(i));
      if (series[i].length)
        el.querySelector('[data-bins]').onclick = () =>
          csv(
            'timeline-' + name(i),
            ['start_us', 'end_us', 'mean_waiting', 'mean_running'],
            series[i],
          );
    }
  }
  if (examples) {
    $('#demo-runs').onclick = () => {
      alternateSeq++;
      alternate = captureSample(1);
      update(0, captureSample(0));
    };
    root.insertAdjacentHTML(
      'beforeend',
      '<section class="run-help"><h2>' +
        t('第一次采集', 'Record your first run') +
        '</h2><p>' +
        t(
          '在任务就绪时申请编号，进入工作进程执行函数时开始计时。同一 Python 进程可记录多线程任务。',
          'Allocate an ID when a task is ready. Time the work inside the worker. Threads must share a Python process.',
        ) +
        '</p><pre>from swarmlab.capture import Capture\nrun = Capture()\nkey = run.ready()\nwith run.task(key):\n    result = sum(range(100000))\nrun.export("out-capture.json")</pre></section>',
    );
    return;
  }
  $('#clear-runs').onclick = () => {
    alternateSeq++;
    alternate = null;
    update(0, null);
  };
  const values = runs.map((r) => (r ? runMetrics(r) : []));
  const fields = [
    'tasks',
    'edges',
    'elapsed_us',
    'queue_p95_us',
    'service_path_us',
    'peak',
    'mean_concurrency',
    'failed',
    'usage_coverage',
    'tokens_complete',
  ];
  const labels = [
    t('任务数', 'Tasks'),
    t('依赖数', 'Edges'),
    t('总历时', 'Elapsed'),
    t('等待 P95', 'Queue p95'),
    t('最长服务路径', 'Longest service path'),
    t('峰值并发', 'Peak concurrency'),
    t('平均并发', 'Mean concurrency'),
    t('失败任务', 'Failed tasks'),
    t('用量覆盖率', 'Usage coverage'),
    'Tokens',
  ];
  const format = (v, j, delta = false) =>
    v == null
      ? '—'
      : (delta && v > 0 ? '+' : '') +
        ([2, 3, 4].includes(j)
          ? num(v / 1000, 3) + ' ms'
          : j === 8
            ? num(v * 100) + (delta ? ' pp' : '%')
            : num(v, 3));
  const delta = (j) => (values.some((v) => v[j] == null) ? null : values[1][j] - values[0][j]);
  const comparable = both && sameStructure(...runs);
  const message = both
    ? comparable
      ? t(
          '任务编号和依赖匹配。请另行核对工作负载和运行环境。',
          'Task IDs and dependencies match. Check workload and environment separately.',
        )
      : t('任务数或依赖不同，已隐藏差值。', 'Different task counts or dependencies. Deltas hidden.')
    : t('添加另一份文件即可对照。', 'Add another file to compare.');
  root.insertAdjacentHTML(
    'beforeend',
    `<section class="run-report"><h2>${t('运行对照', 'Run comparison')}</h2><p>${message} ${t('每张图按自身历时等分为 80 段，纵轴共用。用量不全时不计算总量。', 'Each plot spans its own duration in 80 equal intervals with a shared vertical scale. Partial token totals are omitted.')}</p><div class="scroll"><table><thead><tr><th>${t('指标', 'Metric')}</th><th>A</th><th>B</th><th>B − A</th></tr></thead><tbody>${labels.map((label, j) => `<tr><td>${label}</td><td>${format(values[0][j], j)}</td><td>${format(values[1][j], j)}</td><td>${comparable ? format(delta(j), j, true) : '—'}</td></tr>`).join('')}</tbody></table></div></section>`,
  );
  $('#summary-csv').onclick = () =>
    csv(
      'comparison',
      ['metric', 'a', 'b', 'b_minus_a', 'structure_matches', 'a_source', 'b_source'],
      fields.map((k, j) => [
        k,
        values[0][j],
        values[1][j],
        comparable ? delta(j) : null,
        both ? Number(comparable) : null,
        ...runs.map((r) => (!r ? '' : r.sample ? (r.index ? 'rules' : 'deepseek') : 'local')),
      ]),
    );
}
