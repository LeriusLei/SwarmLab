'use strict';
const $ = (s) => document.querySelector(s),
  root = $('#content');
const token = $('meta[name=studio]').content,
  online = token !== 'offline';
const views = ['team', 'runs', 'study', 'scale', 'new'];
const t = (zh, en) => (swarmPreferences.english ? en : zh);
const navigation = {
  brand: ['研究台', 'Research'],
  team: ['智能体协作', 'Team'],
  runs: ['我的运行', 'My runs'],
  study: ['调度对照', 'Scheduling'],
  scale: ['规模实验', 'Scaling'],
  jobshop: ['大规模求解 ↗', 'Job-shop ↗'],
  traces: ['轨迹库 ↗', 'Traces ↗'],
  new: ['＋ 新建实验', '+ New study'],
};
let tab = 'team',
  loaded = !online,
  errorKind = '',
  draft = null,
  fetching = null,
  index = 0,
  selected = 'demo1',
  mine = [],
  poll,
  selectedCase = '*',
  saving = false;
const roles = ['short', 'due', 'ratio', 'choose'];
const roleLabels = () => [
  t('短工时优先', 'Shortest processing'),
  t('早交期优先', 'Earliest due date'),
  t('工时 / 权重优先', 'Processing / weight'),
  t('协调者', 'Coordinator'),
];
const num = (v, d = 2) =>
  v == null ? '—' : Number(v.toFixed(d)).toLocaleString('en', { maximumFractionDigits: d });
const pp = (v) => (v == null ? '—' : (v > 0 ? '+' : '') + v.toFixed(2));
const cards = (arr) =>
  `<section class="metrics">${arr.map(([title, v, help]) => `<div><small>${title}</small><strong>${v ?? '—'}</strong><small>${help}</small></div>`).join('')}</section>`;
const head = (tag, title, action) =>
  `<div class="row title"><div><b class="eyebrow">${tag}</b><h1>${title}</h1></div>${action}</div>`;
const group = (arr, current, attr) =>
  `<div class="group">${arr.map((v, i) => `<button data-${attr}="${i}" aria-pressed="${i === current}">${v}</button>`).join('')}</div>`;
function bar(seq) {
  if (!seq) return `<span class="muted">${t('未提交有效排列', 'No valid order')}</span>`;
  return `<div class="seq">${[...seq].map((k) => `<b class="job${k}" style="flex:${db.jobs[k][0]}" title="${t(`工件 ${k} · 工时 ${db.jobs[k][0]} · 交期 ${db.jobs[k][1]} · 权重 ${db.jobs[k][2]}`, `Job ${k} · Duration ${db.jobs[k][0]} · Due ${db.jobs[k][1]} · Weight ${db.jobs[k][2]}`)}">${k}</b>`).join('')}</div>`;
}
function renderTeam() {
  const r = db.teams[index],
    o = r.orders,
    c = r.cost,
    total = Math.max(1, r.wall);
  const labels = roleLabels();
  const loss = r.best == null ? null : r.best - r.optimum;
  root.innerHTML =
    head(
      t('协作质量', 'COLLABORATION'),
      t('团队选中了最好的方案吗？', 'Did the team choose the best proposal?'),
      group([t('DeepSeek 实测', 'DeepSeek run'), t('规则基线', 'Rule baseline')], index, 'team'),
    ) +
    `<p class="sub">${t(`单机排序 · 5 个合成工件 · 3 名提案者与 1 名协调者 · ${r.slots} 个并发位 · ${index ? '本地规则执行，无模型调用' : `真实模型调用 ${r.calls} 次，${r.tokens} tokens`}`, `Single machine · 5 synthetic jobs · 3 proposers and 1 coordinator · ${r.slots} slots · ${index ? 'Local rules' : `${r.calls} live calls, ${r.tokens} tokens`}`)}</p>` +
    cards([
      [
        t('最终加权延期', 'Final weighted tardiness'),
        c.choose,
        t('越小越好 · 全局最优 ', 'Lower is better · Optimum ') + r.optimum,
      ],
      [
        t('提案损失', 'Proposal loss'),
        loss,
        t('最佳提案 − 全局最优', 'Best proposal − Global optimum'),
      ],
      [
        t('选择损失', 'Selection loss'),
        r.selection_loss,
        t('最终方案 − 最佳提案', 'Final choice − Best proposal'),
      ],
      [
        t('有效提案', 'Valid proposals'),
        r.valid + ' / 3',
        r.unique + t(' 种不同排列', ' unique orders'),
      ],
    ]) +
    `<div class="grid"><section><div class="row"><h2>${t('提案与决策', 'Proposals and choice')}</h2><small>${t('条宽表示加工时长', 'Width represents processing time')}</small></div>
 <div class="proposal small"><span>${t('角色分工', 'Role')}</span><span>${t('生产顺序　→', 'Job sequence →')}</span><span>${t('延期成本', 'Tardiness')}</span></div>
 ${roles.map((k, i) => `<div class="proposal ${i === 3 ? 'final' : ''}"><div>${labels[i]}<small>${i === 3 ? t('只能从有效提案中选择', 'Chooses from valid proposals') : !o[k] ? t('校验失败', 'Validation failed') : o[k] === o.choose ? t('被选中', 'Selected') : c[k] === r.best ? t('最佳提案', 'Best proposal') : t('有效提案', 'Valid proposals')}</small></div>${bar(o[k])}<strong>${c[k] ?? '—'}</strong></div>`).join('')}
 <p class="insight">${r.optimality_loss === null ? t('没有可评分的最终方案。', 'No valid final decision.') : r.optimality_loss === 0 ? t('团队选中了全局最优排列之一。', 'The team chose a globally optimal order.') : `${t(`总损失 ${r.optimality_loss} = 提案损失 ${loss} + 选择损失 ${r.selection_loss}`, `Total loss ${r.optimality_loss} = proposal loss ${loss} + selection loss ${r.selection_loss}`)}`}</p>
 </section><section><div class="row"><h2>${t('协作时间线', 'Execution timeline')}</h2><small>${num(total / 1000, 3)} ms</small></div>
 <div class="legend"><i></i>${t('就绪至启动', 'Ready to start')} <i></i>${t('任务执行', 'Execution')} <i></i>${t('未通过', 'Failed')}</div>
 ${roles
   .map((k, i) => {
     let [a, b, d] = r.lanes[k];
     return `<div class="lane"><div class="row">${labels[i]}<small>${t(`执行 ${num((d - b) / 1000, 3)} ms`, `Active ${num((d - b) / 1000, 3)} ms`)}</small></div><div class="track" title="${t(`就绪 ${a} μs · 开始 ${b} μs · 结束 ${d} μs`, `Ready ${a} μs · Start ${b} μs · End ${d} μs`)}"><div style="margin-left:${(100 * a) / total}%;width:${(100 * (b - a)) / total}%"></div><div class="${!o[k] ? 'bad' : 'ok'}" style="width:${(100 * (d - b)) / total}%"></div></div></div>`;
   })
   .join('')}
 <small>${t('三个提案任务结束后再启动协调者。等待包含框架开销。此样例的时钟粒度较粗，短间隔可能显示为零。', 'The coordinator starts after all proposers finish. Wait includes framework overhead. The clock resolution rounds some short intervals to zero.')}</small>
 <div class="row foot"><a data-swarm-page href="TEAM.html#run-${index}">${t('查看事件与交接 ↗', 'Open event trace ↗')}</a><button id="teamcsv">${t('下载角色 CSV ↓', 'Download roles CSV ↓')}</button></div></section></div>
 <section class="note"><h2>${t('如何解读这次协作', 'Interpret the run')}</h2>
 <p>${index ? t('按三个规则排序，协调者计算成本。', 'Three deterministic ordering rules and a cost-based selector.') : t('一份提案未形成合法排列，另一份偏离指定排序规则。', 'One proposal failed permutation validation. Another differed from its assigned ordering rule.')} ${t('两组使用相同工件，各运行一次，选择机制不同。', 'Both examples use the same jobs, with one run each and different selection mechanisms.')}</p>
 <details><summary>${t('查看工件、评分公式与复核摘要', 'Jobs, scoring, and run digest')}</summary><p>${t('工时 / 交期 / 权重', 'Duration / due date / weight')}　${Object.entries(
   db.jobs,
 )
   .map(([k, j]) => k + ' ' + j.join('/'))
   .join(
     '　',
   )}. ${t('对每个工件计算 权重 × max(完工时刻 − 交期, 0)，求和后与全部 120 个排列中的最小值比较。', 'Sum weight × max(completion − due date, 0) across jobs. The optimum is the minimum among all 120 orders.')}</p><code>${r.digest}</code></details></section>`;
  captureWidget();
  $('#teamcsv').onclick = () =>
    csv(
      'roles',
      [
        'engine',
        'role',
        'order',
        'cost',
        'ready_us',
        'start_us',
        'end_us',
        'optimal_cost',
        'run_sha256',
      ],
      roles.map((k) => [
        index ? 'local' : 'deepseek',
        k,
        o[k],
        c[k],
        ...r.lanes[k],
        r.optimum,
        r.digest,
      ]),
    );
}
function csv(name, fields, rows) {
  const blob = new Blob([[fields, ...rows].map((row) => row.join(',')).join('\r\n') + '\r\n'], {
    type: 'text/csv',
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name + '.csv';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
const statusText = (status) =>
  ({
    frozen: t('已冻结', 'Frozen'),
    running: t('运行中', 'Running'),
    done: t('已完成', 'Complete'),
    failed: t('未完成', 'Incomplete'),
    locked: t('锁定', 'Locked'),
    interrupted: t('意外中断', 'Interrupted'),
    incompatible: t('运行环境已变化', 'Environment changed'),
    invalid: t('校验异常', 'Invalid'),
  })[status];

function renderOutcomes(s) {
  const { doc: d, result: r } = s,
    p = d.plan;
  const rows = r.pairs.filter((x) => selectedCase === '*' || x.case === selectedCase);
  const vals = rows.filter((x) => x.delta_pp != null).map((x) => x.delta_pp);
  const mean = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
  const wins = vals.filter((v) => v < 0).length,
    loses = vals.filter((v) => v > 0).length;
  const missing = (key) => rows.filter((x) => x[key] == null).length;
  // Keep the same visual scale when filtering a case.
  const max = Math.max(0.01, ...r.pairs.map((x) => Math.abs(x.delta_pp ?? 0)));
  const filtered = selectedCase !== '*';
  const scope = filtered ? selectedCase.toUpperCase() : t('全部算例', 'All cases');
  const link = (x) => {
    const demo = s.id.startsWith('demo');
    const file = demo ? 'PAIRED.html' : 'study-' + s.id + '.html';
    return (
      file +
      swarmPreferences.fragment('lab', {
        dataset: demo ? Number(s.id.slice(4)) : 0,
        pair: r.pairs.indexOf(x),
        pct: d.primary_pct,
        scope: filtered ? selectedCase : null,
      })
    );
  };
  const info = !vals.length
    ? t(
        '当前预算下没有完整配对，无法比较策略。点开一组查看首次提交所需的预算。',
        'No complete pairs at this cap. Open a pair to check the work needed for its first commit.',
      )
    : filtered
      ? t(
          '单个算例的结果是探索性分析。选择「全部」查看协议主结果。',
          'This case is an exploratory subset. Select All to see the protocol result.',
        )
      : t(
          '仅完整配对计入均值。负数有利于长路径优先。',
          'The mean uses complete pairs only. Negative values favor critical-path priority.',
        );
  const filters = group(
    [t('全部', 'All'), ...p.cases],
    ['*', ...p.cases].indexOf(selectedCase),
    'case',
  );
  root.insertAdjacentHTML(
    'beforeend',
    `<div class="row filters"><div class="row">${filters}<span class="scope">${filtered ? t('探索性切片', 'Exploratory subset') : t('协议主结果', 'Primary result')}</span></div>
      <small>${info}</small></div>` +
      cards([
        [
          t('平均差值 · 百分点', 'Mean delta · percentage points'),
          pp(mean),
          t('长路径 − 先到，按最优值归一化', 'Critical path − FIFO, scaled by optimum'),
        ],
        [
          t('完整配对', 'Complete pairs'),
          vals.length + ' / ' + rows.length,
          t(
            `先到缺 ${missing('fifo')} · 长路径缺 ${missing('tail')}`,
            `Missing · FIFO ${missing('fifo')} / critical path ${missing('tail')}`,
          ),
        ],
        [
          t('长路径胜 / 平 / 负', 'Critical path win / tie / loss'),
          wins + ' / ' + (vals.length - wins - loses) + ' / ' + loses,
          scope + t(' · 同预算上限', ' · Same work cap'),
        ],
        [
          t('实际评估次数不同', 'Unequal evaluation counts'),
          rows.filter((x) => x.fifo_spent !== x.tail_spent).length + ' / ' + rows.length,
          t('整批提交可能用不满预算', 'Only full batches can be committed'),
        ],
      ]) +
      `<section id="outcomes">
      <div class="row"><h2>${t('逐对结果', 'Paired outcomes')} · ${scope}</h2>
        <div class="actions">
          ${filtered ? `<button id="filtered-pairs">${scope} CSV ↓</button>` : ''}
          <a class="action" data-swarm-page href="${link(rows[0])}&compare=1">${t('自定义策略 ↗', 'Dispatch sandbox ↗')}</a>
          <button id="pairs">${t('全部配对 CSV ↓', 'All pairs CSV ↓')}</button>
          <a class="action" href="${s.url}" download>${t('完整证据包 ↓', 'Evidence bundle ↓')}</a>
        </div></div>
      <p>${t('点击算例查看该次派发与甘特图。差值 = 100 ×（长路径 − 先到）/ 最优值。', 'Select a case to inspect its dispatches and Gantt chart. Delta = 100 × (critical path − FIFO) / optimum.')}</p>
      <div class="scroll" tabindex="0" role="region" aria-label="${t('逐对结果', 'Paired outcomes')}">
      <table><thead><tr>${[
        t('算例 / 种子', 'Case / seed'),
        t('先运行', 'First policy'),
        t('最优值', 'Optimum'),
        t('先到', 'FIFO'),
        t('长路径', 'Critical path'),
        t('实际评估次数', 'Evaluations') + '<br>' + t('先到 / 长路径 / 上限', 'FIFO / CP / cap'),
        t('← 长路径胜　·　先到胜 →', '← Critical path　·　FIFO →'),
        t('差值', 'Delta'),
      ]
        .map((v) => `<th scope="col">${v}</th>`)
        .join('')}</tr></thead>
      <tbody>${rows
        .map(
          (x) => `<tr>
        <td><a class="pair-link" data-swarm-page href="${link(x)}">${x.case} / ${x.seed} <span aria-hidden="true">↗</span></a></td>
        <td>${x.first === 'fifo' ? t('先到', 'FIFO') : t('长路径', 'Critical path')}</td><td>${x.optimum}</td>
        <td>${x.fifo ?? '—'}</td><td>${x.tail ?? '—'}</td><td>${x.fifo_spent} / ${x.tail_spent} / ${x.cap}</td>
        <td>${x.delta_pp == null ? `<small>${t('未齐', 'Incomplete')}</small>` : `<div class="delta"><i class="${x.delta_pp < 0 ? 'left' : 'right'}" style="width:${(49 * Math.abs(x.delta_pp)) / max}%"></i></div>`}</td><td>${pp(x.delta_pp)}</td></tr>`,
        )
        .join('')}</tbody></table></div>
        <p>${t('进程数会改变批次和可见结果。这里比较解质量，耗时见每组派发明细。', 'Worker count changes batch boundaries and visible results. Open a pair for runtime and wait times.')}</p></section>`,
  );
  function exportRows(items, suffix = '') {
    const keys = Object.keys(r.pairs[0]);
    csv(
      'paired-' + s.id + suffix,
      ['protocol', 'primary_pct', 'workers', 'agents', ...keys, 'archive_sha256', 'analysis_scope'],
      items.map((x) => [
        s.sha,
        d.primary_pct,
        p.workers,
        p.agents,
        ...keys.map((k) => x[k]),
        s.archive_sha256,
        suffix ? 'exploratory_subset' : 'primary',
      ]),
    );
  }
  $('#pairs').onclick = () => exportRows(r.pairs);
  if (filtered) $('#filtered-pairs').onclick = () => exportRows(rows, '-' + selectedCase);
  root.querySelectorAll('[data-case]').forEach(
    (b) =>
      (b.onclick = () => {
        selectedCase = ['*', ...p.cases][Number(b.dataset.case)];
        show();
        root.querySelector('[data-case][aria-pressed=true]').focus({ preventScroll: true });
      }),
  );
}

function renderStudy() {
  const list = [...db.studies.map((s, i) => ({ ...s, id: 'demo' + i })), ...mine];
  const s = list.find((t) => t.id === selected);
  if (!s) {
    root.innerHTML =
      head(
        t('配对实验', 'PAIRED EXPERIMENT'),
        t('调度策略对照', 'Compare scheduling policies'),
        '',
      ) +
      '<section>' +
      (loaded
        ? t(
            '没有找到指定的实验，请确认已启动对应的本地研究台。',
            'Study unavailable. Check that you opened the matching local workbench.',
          )
        : t('正在读取实验档案…', 'Loading studies…')) +
      ' <button id="samples">' +
      t('查看示例', 'View samples') +
      '</button></section>';
    $('#samples').onclick = () => {
      selected = 'demo1';
      selectedCase = '*';
      show();
    };
    return;
  }
  if (!s.doc?.plan.cases.includes(selectedCase)) selectedCase = '*';
  root.innerHTML = head(
    t('配对实验', 'PAIRED EXPERIMENT'),
    t('调度策略对照', 'Compare scheduling policies'),
    `<select aria-label="${t('实验档案', 'Study archive')}" id="archive">${list.map((item) => `<option value="${item.id}" ${item === s ? 'selected' : ''}>${item.id.startsWith('demo') ? t('示例', 'Sample') : t('实验 ', 'Study ') + item.id.slice(0, 6)} · ${item.doc ? item.doc.plan.workers + t(' 进程 · ', item.doc.plan.workers === 1 ? ' worker · ' : ' workers · ') : ''}${statusText(item.status)}</option>`).join('')}</select>`,
  );
  $('#archive').onchange = (e) => {
    selected = e.target.value;
    selectedCase = '*';
    show();
    $('#archive').focus({ preventScroll: true });
  };
  if (!s.doc) {
    root.insertAdjacentHTML(
      'beforeend',
      `<section>${t('协议或证据未通过校验。请检查本地实验目录。', 'Validation failed. Check the local study folder.')}</section>`,
    );
    return;
  }
  const d = s.doc,
    p = d.plan,
    r = s.result;
  root.insertAdjacentHTML(
    'beforeend',
    `<p class="sub">${t(`${p.agents} 个逻辑智能体 · ${p.workers} 个工作进程 · ${p.layers} 层 · 探索率 ${p.explore}% · 主要预算 ${d.primary_pct}% · ${d.order.length} 个配对`, `${p.agents} logical agents · ${p.workers} ${p.workers === 1 ? 'worker' : 'workers'} · ${p.layers} layers · ${p.explore}% exploration · ${d.primary_pct}% work cap · ${d.order.length} pairs`)}</p>`,
  );
  if (r) renderOutcomes(s);
  root.insertAdjacentHTML(
    'beforeend',
    `<section class="note"><div class="row"><h2>${statusText(s.status)} · ${t('实验协议', 'Protocol')}</h2><button id="doc">${t('保存协议 ↓', 'Save protocol ↓')}</button></div><p>${t('算例', 'Cases')} ${p.cases.join(' / ')}　${t('种子', 'Seeds')} ${p.seeds.join(' / ')}. ${t('开始前请另存 SHA-256，供独立校验。', 'Save the SHA-256 before running the experiment.')}</p><code>${s.sha}</code>
 ${s.status === 'running' ? `<p>${t(`已提交 ${s.progress} / ${d.order.length} 对。`, `Committed ${s.progress} / ${d.order.length} pairs.`)}</p><progress max="${d.order.length}" value="${s.progress}"></progress>` : s.status === 'locked' ? `<p>${t('检测到运行锁。请先检查是否仍有进程运行。', 'Study lock found. Check the running process before resuming.')}</p>` : ['frozen', 'failed'].includes(s.status) ? `<p>${t('确认参数后运行。中断后从未完成的配对继续。', 'Confirm the design before running. Resume starts at the first uncommitted pair.')}</p><button class="primary" id="run">${s.status === 'failed' ? t('继续运行', 'Resume run') : t('确认运行', 'Start run')}</button>` : ''}</section>`,
  );
  $('#doc').onclick = () => {
    let a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([s.raw], { type: 'application/json' }));
    a.download = s.id + '-protocol.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };
  if (s.status === 'incompatible') {
    const warning = document.createElement('p');
    warning.textContent = t(
      '当前 Python、系统、时钟或处理器配置与冻结时不同。请在原环境继续，或新建实验。',
      'The Python version, OS, clock or CPU configuration changed. Resume in the original environment or create a new study.',
    );
    root.lastElementChild.append(warning);
  }
  if (s.status === 'interrupted') {
    const warning = document.createElement('p');
    warning.textContent = t(
      `原进程已退出，已保存 ${s.progress} / ${d.order.length} 对。恢复时保留旧锁记录，校验已有结果后继续。`,
      `The process exited with ${s.progress} / ${d.order.length} pairs saved. Recovery archives the old lock and verifies existing results before continuing.`,
    );
    const resume = document.createElement('button');
    resume.id = 'run';
    resume.className = 'primary';
    resume.textContent = t('恢复并继续', 'Recover and resume');
    root.lastElementChild.append(warning, resume);
  }
  if ($('#run')) {
    const busy = mine.find((item) => item.status === 'running');
    if (busy) {
      $('#run').disabled = true;
      $('#run').textContent = t('另一实验运行中，请稍候', 'Another study is running');
    } else
      $('#run').onclick = async (event) => {
        const button = event.currentTarget;
        button.disabled = true;
        await act(s.status === 'interrupted' ? 'recover' : 'run', { id: s.id, sha: s.sha });
        if (button.isConnected) button.disabled = false;
      };
  }
}
function renderNew() {
  root.innerHTML =
    head(
      t('实验设计', 'EXPERIMENT DESIGN'),
      t('新建调度实验', 'New scheduling study'),
      `<em>${online ? t('仅本机运行', 'Local session') : t('离线快照', 'Offline snapshot')}</em>`,
    ) +
    (!online
      ? `<section><h2>${t('启动本地研究台', 'Start the local workbench')}</h2><p>${t('双击项目目录中的', 'Open')} <code>Start-Swarmlab.cmd</code>${t('，在自动打开的页面创建实验。需要 Python 3.11 或更高版本。', ' to create studies. Requires Python 3.11 or newer.')}</p><p>${t('macOS 和 Linux 用户可在项目目录运行', 'On macOS or Linux, run')} <code>sh start-swarmlab.sh</code></p><p>${t('遇到启动问题可在项目目录运行', 'For startup diagnostics, run')} <code>python -B -m swarmlab.studio --doctor</code></p><button data-tab="study">${t('先查看配对示例 →', 'View example pairs →')}</button></section>`
      : `<section class="config"><h2>${t('1　选择工作负载', 'Workload')}</h2><p>${t('每个算例与种子用相同的候选空间比较先到先派和长路径优先。', 'Each case and seed pairs FIFO with critical-path priority on shared candidate workloads.')}</p><div class="checks">${['ft06', 'ft10', 'la16', 'abz5'].map((k, i) => `<label><input type="checkbox" value="${k}" ${i < 2 ? 'checked' : ''}> ${k}</label>`).join('')}</div>
 <div class="form"><label>${t('逻辑智能体', 'Logical agents')}<select id="agents"><option>16</option><option selected>64</option><option>128</option><option>256</option><option>512</option><option>1024</option><option>2048</option><option>4096</option><option>8192</option></select></label><label>${t('工作进程', 'Worker processes')}<select id="workers"><option>1</option><option selected>2</option><option>4</option></select></label><label>${t('种子（最多 8 个，不重复）', 'Seeds (up to 8 unique values)')}<input id="seeds" value="11, 23" maxlength="96"></label><label>${t('主要评估预算 %', 'Primary work cap %')}<input type="number" min="1" max="100" id="budget" value="25"></label></div>
 <h2>${t('2　确认比较方法', 'Comparison')}</h2><p>${t('4 层、10% 探索率。主指标为完整配对的平均最优差距之差。缺失不插补。全预算和时间截点为辅助指标。', 'Four layers and 10% exploration. Primary outcome is the mean paired difference in optimality gaps. Missing outcomes stay blank. Full-budget and timed outcomes are secondary.')}</p>
 <div id="preflight" role="status"></div>
 <div class="row"><small id="estimate"></small><button class="primary" id="freeze">${t('冻结实验协议 →', 'Freeze protocol →')}</button></div></section>`);
  if (!online) return;
  if (draft) {
    for (const name of ['agents', 'workers', 'budget', 'seeds']) $('#' + name).value = draft[name];
    root.querySelectorAll('input[type=checkbox]').forEach((e) => {
      e.checked = draft.cases.includes(e.value);
    });
  }
  const panel = $('#preflight'),
    freeze = $('#freeze');
  let revision = 0,
    timer,
    pending,
    checked;
  function update() {
    const raw = $('#seeds')
        .value.trim()
        .split(/[,，\s]+/),
      seeds = raw.map(Number),
      cases = Array.from(root.querySelectorAll('input:checked'), (e) => e.value),
      primary_pct = +$('#budget').value;
    draft = {
      agents: $('#agents').value,
      workers: $('#workers').value,
      budget: $('#budget').value,
      seeds: $('#seeds').value,
      cases,
    };
    const work = +draft.agents * cases.length * seeds.length;
    let error = '';
    if (!cases.length) error = t('请至少选择一个算例。', 'Select at least one case.');
    else if (!raw.every((k) => /^\d+$/.test(k)) || Math.max(...seeds) >= 2 ** 31)
      error = t(
        '种子应为 0 至 2,147,483,647 的整数，用逗号或空格分隔。',
        'Use whole seeds from 0 to 2,147,483,647, separated by commas or spaces.',
      );
    else if (seeds.length > 8) error = t('最多可选 8 个种子。', 'Enter at most eight seeds.');
    else if (new Set(seeds).size !== seeds.length)
      error = t('种子重复，请保留不重复的种子。', 'Duplicate seeds. Use each seed only once.');
    else if (!Number.isInteger(primary_pct) || primary_pct < 1 || primary_pct > 100)
      error = t('主要评估预算应为 1 至 100 的整数。', 'Enter a whole work cap between 1 and 100.');
    else if (work > 32768)
      error = t(
        `每策略 ${num(work)} 个逻辑节点，超过 32,768 上限。请减少算例、种子或智能体。`,
        `${num(work)} nodes per policy exceeds 32,768. Reduce cases, seeds or agents.`,
      );
    const serial = ++revision;
    clearTimeout(timer);
    pending?.abort();
    checked = null;
    freeze.disabled = true;
    panel.className = '';
    panel.replaceChildren();
    $('#estimate').textContent =
      error ||
      t(
        `${cases.length * seeds.length} 对 · ${num(work)} 个逻辑节点 / 策略`,
        `${cases.length * seeds.length} pairs · ${num(work)} logical nodes per policy`,
      );
    if (error) return;
    const spec = { seeds, cases, primary_pct, agents: +draft.agents, workers: +draft.workers };
    panel.textContent = t('正在检查首次提交所需的预算…', 'Checking first-commit coverage…');
    timer = setTimeout(async () => {
      if (!panel.isConnected) return;
      pending = new AbortController();
      try {
        const resp = await fetch('/preview', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Studio': token },
          body: JSON.stringify(spec),
          signal: pending.signal,
        });
        if (!resp.ok) throw Error();
        const x = await resp.json();
        if (!panel.isConnected || revision !== serial) return;
        const partial = x.both < x.planned;
        panel.className = partial || primary_pct === 100 ? 'caution' : '';
        const b = document.createElement('b');
        b.textContent = t(
          `预算内可比较 ${x.both} / ${x.planned} 对`,
          `${x.both} / ${x.planned} comparable pairs`,
        );
        const msg = document.createElement('div');
        msg.textContent =
          primary_pct === 100
            ? t(
                '完整搜索时两种策略得到相同方案，主差值将为零。若要研究早期质量，可降低预算。',
                'Both policies reach the same final solution at 100%. Use a smaller cap to study early quality.',
              )
            : partial
              ? t(
                  `先到缺 ${x.missing.fifo} 对，长路径缺 ${x.missing.tail} 对。当前预算不足以提交所有首批结果。`,
                  `Missing first batches · FIFO ${x.missing.fifo}, critical path ${x.missing.tail}. The cap excludes some initial batches.`,
                )
              : t(
                  `两种策略都能提交首批结果，最低预算为 ${x.minimum_pct}%。仅按计划计算，尚未求解。`,
                  `Both policies can commit a first batch at ${x.minimum_pct}% or more. This check uses the plan only.`,
                );
        panel.replaceChildren(b, msg);
        if (partial) {
          const fix = document.createElement('button');
          fix.id = 'use-minimum';
          fix.textContent = t(
            `改用 ${x.minimum_pct}% 覆盖全部配对`,
            `Use ${x.minimum_pct}% to cover every pair`,
          );
          fix.onclick = () => {
            $('#budget').value = x.minimum_pct;
            update();
          };
          panel.append(fix);
        }
        checked = spec;
        freeze.disabled = saving;
      } catch {
        if (!panel.isConnected || revision !== serial) return;
        panel.className = 'caution';
        const retry = document.createElement('button');
        retry.textContent = t('重试', 'Retry');
        retry.onclick = update;
        panel.replaceChildren(
          t(
            '预算检查失败，请确认本机服务仍在运行。',
            'Budget check failed. Check the local server.',
          ),
          retry,
        );
      }
    }, 160);
  }
  root.querySelectorAll('input,select').forEach((e) => (e.oninput = update));
  update();
  freeze.onclick = async () => {
    if (!checked || saving) return;
    freeze.disabled = true;
    await act('freeze', checked);
    if (freeze.isConnected && checked) freeze.disabled = false;
  };
}
function rememberStudio(push = false) {
  const options = {
    team: { run: index || null },
    runs: {},
    study: { archive: selected, scope: selectedCase === '*' ? null : selectedCase },
    scale: { size: scaleSize, deadline: scaleDeadline },
    new: {},
  };
  swarmPreferences.remember(tab, options[tab], push);
}
function restoreStudio() {
  const route = swarmPreferences.route(),
    args = route.args;
  tab = views.includes(route.name) ? route.name : 'team';
  if (tab === 'team') index = route.integer('run', 0, db.teams.length - 1, 0);
  if (tab === 'study') {
    const id = args.get('archive');
    selected = /^(?:demo[01]|[a-f0-9]{16})$/.test(id) ? id : 'demo1';
    selectedCase = args.get('scope') || '*';
    if (!/^[a-z0-9]{1,12}$/.test(selectedCase)) selectedCase = '*';
  }
  if (tab === 'scale') {
    const design = db.scale.plan.design;
    const opt = (key, values) => values.find((x) => x === Number(args.get(key))) ?? values.at(-1);
    scaleSize = opt('size', design.sizes);
    scaleDeadline = opt('deadline', design.deadlines_ms);
  }
  show();
}
function show(next = tab, push = false) {
  const details = next === tab ? Array.from(root.querySelectorAll('details'), (d) => d.open) : [];
  tab = next;
  document.title = 'Swarmlab · ' + t('多智能体研究台', 'Multi-Agent Research Workbench');
  for (const el of document.querySelectorAll('[data-i18n]'))
    el.textContent = t(...navigation[el.dataset.i18n]);
  const language = $('#lang');
  language.textContent = t('English', '中文');
  language.lang = t('en', 'zh-CN');
  swarmPreferences.themeButton($('#theme'));
  document
    .querySelectorAll('header [data-tab]')
    .forEach((b) => b.setAttribute('aria-pressed', b.dataset.tab === tab));
  ({ team: renderTeam, runs: renderRuns, study: renderStudy, scale: renderScale, new: renderNew })[
    tab
  ]();
  root.querySelectorAll('details').forEach((d, i) => {
    if (details[i]) d.open = true;
  });
  swarmPreferences.apply();
  rememberStudio(push);
  displayNotice();
}
async function refresh() {
  if (fetching) return fetching;
  fetching = readStudies();
  try {
    await fetching;
  } finally {
    fetching = null;
  }
}

async function readStudies() {
  clearTimeout(poll);
  const res = await fetch('/studies', { headers: { 'X-Studio': token } });
  if (!res.ok) throw Error();
  const next = await res.json();
  const changed = !loaded || JSON.stringify(mine) !== JSON.stringify(next);
  loaded = true;
  mine = next;
  if (errorKind === 'refresh') {
    errorKind = '';
    displayNotice();
  }
  if (changed && tab === 'study') show();
  if (mine.some((s) => s.status === 'running') || tab === 'study')
    poll = setTimeout(
      () => refresh().catch(failed),
      mine.some((s) => s.status === 'running') ? 1500 : 10000,
    );
}
function displayNotice() {
  const box = $('#notice');
  box.replaceChildren();
  if (!errorKind) return;
  box.textContent =
    errorKind === 'refresh'
      ? t(
          '未能刷新实验，当前状态可能已过期。请检查本地服务。',
          'Could not refresh studies. Status may be stale. Check the local server.',
        )
      : t(
          '操作未确认。请先刷新档案确认状态，避免重复提交。',
          'Action not confirmed. Refresh studies before resubmitting.',
        );
  const retry = document.createElement('button');
  retry.textContent = t('重新读取', 'Refresh');
  retry.onclick = () => {
    errorKind = '';
    displayNotice();
    refresh().catch(failed);
  };
  box.append(' ', retry);
}
function failed() {
  errorKind = 'refresh';
  displayNotice();
}
async function act(route, data) {
  if (saving) return;
  saving = true;
  try {
    const res = await fetch('/' + route, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Studio': token },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw Error();
    if (route === 'freeze') selected = (await res.json()).id;
    if (fetching) await fetching;
    clearTimeout(poll);
    selectedCase = '*';
    await refresh();
    errorKind = '';
    show('study', tab !== 'study');
    window.scrollTo(0, 0);
  } catch {
    errorKind = 'act';
    displayNotice();
  } finally {
    saving = false;
  }
}
document.addEventListener('click', (e) => {
  let b = e.target.closest('button');
  if (!b) return;
  if (b.id === 'lang') {
    swarmPreferences.toggleLanguage();
    show();
  }
  if (b.id === 'theme') {
    swarmPreferences.toggleTheme();
    swarmPreferences.themeButton(b);
  }
  if (b.dataset.tab) {
    show(b.dataset.tab, b.dataset.tab !== tab);
    window.scrollTo(0, 0);
    if (online && tab === 'study') refresh().catch(failed);
  }
  if (b.dataset.team) {
    index = +b.dataset.team;
    show();
  }
});
