const initialRoute = swarmPreferences.route();
const linkedPage = initialRoute.args.get('view');
const initialPage =
  initialRoute.name === 'lab' && labData.length
    ? 'lab'
    : ['schedule', 'review', 'events'].includes(linkedPage)
      ? linkedPage
      : 'home';
let r,
  scale,
  tasks,
  selected,
  idsOnly,
  zoom = 1,
  mode = 'task',
  filter = 'all',
  page = viewState.page ?? initialPage;
const marks = viewState.marks ?? new Map(),
  state = (p) => marks.get(p) || 'pending';
const color = (t) => colors[tasks.indexOf(t) % colors.length];
const friendly = {
  mock: reportText('协作与重试'),
  'langgraph-deepseek': reportText('DeepSeek · 四角色实测'),
  'langgraph-local': reportText('LangGraph · 规则基线'),
  'deepseek-live': reportText('DeepSeek 实测'),
  langgraph: 'LangGraph',
  'openai-agents': 'OpenAI Agents SDK',
};
const pages = {
  lab: reportText('调度实验台'),
  home: reportText('多智能体运行分析'),
  schedule: reportText('调度分析'),
  review: reportText('行为复核'),
  events: reportText('事件明细'),
};
const titles = {
  pending: reportText('待复核'),
  keep: reportText('已保留'),
  skip: reportText('已忽略'),
};
const rules = {
  retry: [
    'retry',
    'purple',
    reportText('重试记录'),
    reportText('检查失败原因和退避时长，重试后有独立的结果验收吗？'),
  ],
  queue: [
    'wait',
    'gold',
    reportText('进入资源队列'),
    reportText('资源何时释放？是否有可并行执行的任务？'),
  ],
  usage: [
    'cube',
    'blue',
    reportText('用量缺失'),
    reportText('调用是否有服务商用量凭据？失败也可能计费。'),
  ],
  quality: [
    'flag',
    'good',
    reportText('缺少明确的运行级验收'),
    reportText('任务级验收能覆盖整个交付结果吗？'),
  ],
  decision: [
    'tree',
    'purple',
    reportText('调度选项不完整'),
    reportText('记录的可行动作足以比较备选方案吗？'),
  ],
  request_failed: [
    'warn',
    'bad',
    reportText('调用失败'),
    reportText('检查请求是否到达服务端，以及后续如何恢复。'),
  ],
  handoff: [
    'swap',
    'gold',
    reportText('交接证据不全'),
    reportText('确认发送、签收和开始处理的时间是否可比较。'),
  ],
};
function describe(p) {
  const [k, t, label, q] = rules[p.rule];
  const prefix = {
    retry: reportText('任务 '),
    queue: reportText('任务 '),
    usage: reportText('调用 '),
    decision: reportText('决策 '),
    handoff: reportText('交接 '),
    request_failed: reportText('任务 '),
  };
  const labelText =
    p.rule === 'retry' && r.events.some((e) => e.id === p.anchor && e.kind === 'attempt.failed')
      ? reportText('失败后重试')
      : label;
  const title = p.rule === 'quality' ? label : prefix[p.rule] + p.subject + ' · ' + labelText;
  const desc = {
    retry: reportText('失败至技术完成 ') + fmt(p.ms),
    queue: reportText('排队持续 ') + fmt(p.ms),
    usage: reportText('无法确认完整 Token 数'),
    quality: reportText('执行状态与结果质量分开记录'),
    decision: reportText('候选集覆盖不完整'),
    handoff: reportText('阶段或时钟缺失'),
    request_failed: reportText('模型请求返回错误'),
  };
  return { k, t, title, desc: desc[p.rule], q };
}
function row(k, t, title, desc, fn, side) {
  const b = button('', 'item', fn),
    copy = el('div', 'copy');
  copy.append(el('b', '', title), el('small', '', desc));
  b.title = title + ' · ' + desc;
  b.append(symbol(k, t), copy);
  if (side) b.append(side);
  b.append(icon('next'));
  return b;
}
function selectTask(t) {
  selected = t;
  for (const a of document.querySelectorAll('#home [data-task]'))
    a.classList.toggle('selected', a.dataset.task === t);
  const f = $('focus');
  f.replaceChildren();
  if (t)
    f.append(
      reportText('已选任务 ') + t,
      button(reportText('取消选择'), 'text', () => selectTask(null)),
    );
}
function taskDetail(t) {
  selectTask(t);
  const ev = byTask(t),
    arcs = r.edges.filter(([a, b]) => a === t || b === t);
  show(
    reportText('任务 ') + t,
    [...ev.map((e) => e.id), ...arcs.map((x) => x[2])],
    reportText('活动 ') +
      fmt(duration(t)) +
      ' · ' +
      ev.filter((e) => e.kind === 'task.started').length +
      reportText(' 次尝试') +
      (arcs.length ? ' · ' + arcs.map(([a, b]) => a + ' → ' + b).join('，') : ''),
  );
}
function record(e, label = '') {
  const d = el('div', 'fact' + (label ? ' anchor' : ''));
  d.append(
    el('b', '', (label ? label + ' · ' : '') + e.kind),
    el(
      'small',
      '',
      [
        e.id,
        fmt(e.at),
        e.task === '-' ? '' : reportText('任务 ') + e.task,
        e.actor,
        e.attempt,
        e.status,
      ]
        .filter(Boolean)
        .join(' · '),
    ),
  );
  return d;
}
function show(title, ids, hint = '', point = null) {
  const box = $('detail'),
    dlg = $('drawer'),
    set = new Set(point ? point.evidence : ids);
  const events = r.events.filter((e) => set.has(e.id));
  $('detailname').textContent = title;
  box.replaceChildren();
  if (hint) box.append(el('p', '', hint));
  function jump() {
    idsOnly = set;
    $('filter').value = '';
    dlg.close();
    navigate('events');
  }
  if (events.length)
    box.append(
      button(
        reportText('查看相关事件（') + events.length + (swarmPreferences.english ? ') →' : '） →'),
        'text',
        jump,
      ),
    );
  if (point) {
    const info = describe(point),
      p = el('div', 'prompt'),
      actions = el('div', 'tags');
    p.append(el('b', '', info.q), actions);
    for (const [key, desc] of Object.entries({
      keep: reportText('保留用例'),
      skip: reportText('忽略'),
      pending: reportText('撤销标记'),
    })) {
      if (key === state(point)) continue;
      actions.append(
        button(desc, key === 'keep' ? 'primary' : '', () => {
          marks.set(point, key);
          $('review-status').textContent = '';
          dlg.close();
          reviews();
          notify(titles[key] + reportText(' · 标记仅保留在本页'));
        }),
      );
    }
    box.append(p);
    const anchor = r.events.find((e) => e.id === point.anchor);
    const prior = r.events
      .filter(
        (e) =>
          anchor.at != null &&
          e.at != null &&
          e.at < anchor.at &&
          (anchor.task === '-' || anchor.task === e.task) &&
          !set.has(e.id),
      )
      .sort((a, b) => a.at - b.at)
      .slice(-3);
    if (prior.length) {
      box.append(el('h3', '', reportText('触发前的邻近事件')));
      for (const e of prior) box.append(record(e));
    }
    box.append(el('h3', '', reportText('触发事件')), record(anchor, reportText('触发')));
    const related = events.filter((e) => e.id !== point.anchor);
    if (related.length) {
      box.append(el('h3', '', reportText('相关证据')));
      for (const e of related)
        box.append(
          record(
            e,
            e.at != null && anchor.at != null && e.at > anchor.at
              ? reportText('后续')
              : e.at != null && e.at === anchor.at
                ? reportText('同一时刻')
                : '',
          ),
        );
    }
    box.append(
      el(
        'p',
        '',
        reportText(
          '同一时刻或同次尝试的事件未必有因果关系。保留用例只记录事件索引，无法从元数据还原模型输入。',
        ),
      ),
    );
  } else {
    if (!events.length) box.append(el('p', '', reportText('无匹配事件')));
    for (const e of events) box.append(record(e));
  }
  dlg.showModal();
  dlg.scrollTop = 0;
}
function reviews() {
  const pending = r.points.filter((p) => state(p) === 'pending');
  for (const id of ['pending', 'badge']) $(id).textContent = pending.length;
  for (const b of $('reviewfilter').children) {
    const k = b.dataset.kind;
    b.setAttribute('aria-pressed', k === filter);
    b.textContent =
      (titles[k] || reportText('全部')) +
      ' ' +
      r.points.filter((p) => k === 'all' || state(p) === k).length;
  }
  function fill(id, items, home) {
    const list = $(id);
    list.replaceChildren();
    for (const p of items) {
      const a = describe(p),
        at = r.events.find((e) => e.id === p.anchor).at;
      const badge = home
        ? el('span', 'time', fmt(at))
        : el(
            'span',
            'tag ' + { keep: 'good', pending: 'purple', skip: '' }[state(p)],
            titles[state(p)],
          );
      list.append(
        row(
          a.k,
          a.t,
          a.title,
          a.desc,
          () => {
            if (tasks.includes(p.subject) && ['queue', 'retry', 'request_failed'].includes(p.rule))
              selectTask(p.subject);
            show(a.title, p.evidence, a.desc, p);
          },
          badge,
        ),
      );
    }
    if (!items.length)
      list.append(
        el('div', 'empty', home ? reportText('当前没有待复核行为') : reportText('该分类暂无记录')),
      );
  }
  fill('highlights', pending.slice(0, 4), true);
  fill(
    'cases',
    r.points.filter((p) => filter === 'all' || state(p) === filter),
    false,
  );
}
function meter(a, b = 0) {
  const m = el('div', 'meter');
  for (const n of [a, b]) {
    const bar = el('span');
    bar.style.width = 100 * n + '%';
    m.append(bar);
  }
  return m;
}
function details() {
  const h = $('handoff'),
    c = $('calls'),
    d = $('decisions');
  for (const n of [h, c, d]) n.replaceChildren();
  for (const i of r.handoffs)
    h.append(
      row(
        'swap',
        'blue',
        (i.sender || '?') + ' → ' + (i.recipient || '?'),
        reportText('发送至接收 ') +
          fmt(i.received_ms) +
          reportText(' · 确认后等待 ') +
          fmt(i.after_ack_ms),
        () =>
          show(
            reportText('交接 ') + i.id,
            i.evidence,
            reportText('发送至开始处理 ') + fmt(i.total_ms),
          ),
        el('b', '', fmt(i.total_ms)),
      ),
    );
  for (const i of r.retries)
    h.append(
      row(
        'retry',
        'purple',
        i.prior + ' → ' + i.next,
        reportText('任务 ') + i.task + reportText(' · 失败至技术完成'),
        () =>
          show(
            reportText('重试 ') + i.next,
            i.evidence,
            reportText('失败至技术完成 ') + fmt(i.technical_ms),
            r.points.find((p) => p.rule === 'retry' && p.anchor === i.evidence[0]),
          ),
        el('b', '', fmt(i.technical_ms)),
      ),
    );
  for (const i of r.calls) {
    const status =
        i.success == null
          ? reportText('未返回')
          : i.success
            ? reportText('成功')
            : reportText('失败'),
      desc =
        reportText('输入 / 输出 ') +
        (i.input ?? '?') +
        ' / ' +
        (i.output ?? '?') +
        ' · ' +
        fmt(i.latency);
    const b = row(
      'cube',
      i.success ? 'blue' : 'gold',
      i.id + ' · ' + status + (i.reason ? ' · ' + i.reason : ''),
      desc,
      () => show(reportText('模型调用 ') + i.id, i.evidence, desc + ' · ' + i.basis),
    );
    if (i.input != null && i.output != null && i.input + i.output > 0)
      b.querySelector('.copy').append(
        meter(i.input / (i.input + i.output), i.output / (i.input + i.output)),
      );
    c.append(b);
  }
  const tags = $('cost');
  tags.replaceChildren();
  tags.className = 'tags';
  if (r.model_calls)
    tags.append(
      el('small', '', reportText('账单覆盖 ') + r.billed_covered + ' / ' + r.model_calls),
    );
  for (const [basis, amt] of Object.entries(r.charges))
    tags.append(
      el(
        'small',
        '',
        basis.replace('estimated', reportText('估算')).replace('billed', reportText('实付')) +
          ' ' +
          amt,
      ),
    );
  for (const i of r.decisions) {
    const card = row(
      'tree',
      'purple',
      i.policy + ' · ' + i.version + ' → ' + i.selected,
      i.id + ' · ' + i.mode + ' · ' + i.coverage,
      () => show(reportText('调度决策 ') + i.id, [i.event], reportText('选择 ') + i.selected),
    );
    d.append(card);
    for (const a of i.actions) {
      const n = el(
        'div',
        'fact',
        a.id +
          (a.id === i.selected ? reportText(' · 已选') : '') +
          (a.feasible == null
            ? reportText(' · 可行性未知')
            : a.feasible
              ? reportText(' · 可行')
              : reportText(' · 不可行')) +
          reportText(' · 记录概率 ') +
          (a.p == null ? reportText('未知') : pct(a.p)),
      );
      if (a.p != null) n.append(meter(a.p));
      d.append(n);
    }
  }
  for (const n of [h, c, d])
    if (!n.children.length) n.append(el('div', 'empty', reportText('没有对应的记录')));
  $('quality').className =
    'tag ' + (r.quality === 'pass' ? 'good' : r.quality === 'fail' ? 'bad' : 'gold');
  $('quality').textContent = reportText('整体验收 · ') + (verdict[r.quality] || r.quality);
  const list = $('notice');
  list.className = 'inside tags';
  list.replaceChildren();
  for (const k of r.issues) list.append(el('small', '', issues[k] || k));
  if (!r.issues.length) list.append(el('small', '', reportText('未发现已知完整性问题')));
}
function records() {
  if (r.source === 'mast') return publicRecords();
  const f = $('filter').value.trim().toLowerCase(),
    rows = $('rows');
  rows.replaceChildren();
  for (const e of r.events) {
    if ((idsOnly && !idsOnly.has(e.id)) || !Object.values(e).join(' ').toLowerCase().includes(f))
      continue;
    const tr = el('tr');
    for (const x of [e.id, fmt(e.at), e.kind, e.task, e.actor, e.attempt, e.status])
      tr.append(el('td', x === 'error' ? 'bad' : '', x ?? '—'));
    rows.append(tr);
  }
  $('none').hidden = !!rows.children.length;
  $('eventcount').textContent = rows.children.length + ' / ' + r.events.length;
  $('reset').textContent = idsOnly ? reportText('退出证据筛选') : reportText('全部事件');
  $('scroll').scrollTop = 0;
}
function navigate(name) {
  page = name;
  $('title').textContent = pages[name];
  for (const b of $('nav').children) {
    const active = b.dataset.view === name;
    $(b.dataset.view).hidden = !active;
    if (active) b.setAttribute('aria-current', 'page');
    else b.removeAttribute('aria-current');
  }
  const isLab = name === 'lab';
  document.querySelector('.titlebar').hidden = isLab;
  document.querySelector('footer').hidden = isLab;
  $('export').hidden = isLab || r?.source === 'mast';
  if (isLab) openLab();
  else {
    swarmPreferences.remember('run-' + $('run').value, { view: name === 'home' ? null : name });
    if (['langgraph-deepseek', 'langgraph-local'].includes(r.source)) {
      const home = document.querySelector('.return-home');
      home.href =
        'RESEARCH.html' +
        swarmPreferences.fragment('team', { run: r.source === 'langgraph-local' ? 1 : 0 });
      swarmPreferences.apply();
    }
  }
  document.title = 'Swarmlab · ' + pages[name];
  if (name === 'events') records();
  if (name === 'schedule') renderSchedule();
  if (name === 'home') refreshCharts();
  window.scrollTo(0, 0);
}
function loadRun(preferredTime) {
  r = reports[Number($('run').value)];
  idsOnly = null;
  $('filter').value = '';
  $('review-status').textContent = '';
  const isPublic = r.source === 'mast';
  setPublicMode(isPublic);
  if (isPublic) {
    renderPublic(preferredTime);
    navigate(page);
    return;
  }
  scale = Math.max(1, r.wall_ms || 0, ...r.intervals.map((i) => i.end));
  tasks = [
    ...new Set([
      ...r.events.filter((e) => e.kind === 'task.created').map((e) => e.task),
      ...r.intervals.map((i) => i.task),
    ]),
  ].sort();
  selected = null;
  mode = 'task';
  zoom = 1;
  filter = 'all';
  $('badge').hidden = false;
  $('status').hidden = false;
  $('status').className =
    r.outcome === 'success' ? 'good' : r.outcome === 'failure' ? 'bad' : 'gold';
  $('status').replaceChildren(
    icon(r.outcome === 'success' ? 'ok' : 'warn'),
    verdict[r.outcome] || r.outcome,
  );
  $('subtitle').textContent =
    'Swarmlab  ·  ' +
    r.events.length +
    reportText(' 条事件  ·  ') +
    r.duplicates +
    reportText(' 条重复已去除');
  $('digest').textContent = r.run + ' · SHA-256 ' + r.digest;
  metrics();
  distribution();
  details();
  reviews();
  setMode(mode, false);
  navigate(page);
  for (const id of ['plot', 'canvas']) {
    $(id).scrollTop = 0;
    $(id).scrollLeft = 0;
  }
}
function setMode(m, redraw = true) {
  mode = m;
  zoom = 1;
  for (const b of $('layer').children) b.setAttribute('aria-pressed', b.dataset.mode === mode);
  if (redraw && page === 'home') network();
  $('canvas').scrollLeft = 0;
  $('canvas').scrollTop = 0;
}
let notice;
function notify(text) {
  const msg = $('message');
  msg.textContent = text;
  msg.hidden = false;
  clearTimeout(notice);
  notice = setTimeout(() => (msg.hidden = true), 2400);
}
for (const e of document.querySelectorAll('[data-icon]')) e.prepend(icon(e.dataset.icon));
document.querySelector('.select').append(icon('down'));
for (const b of $('nav').children) b.onclick = () => navigate(b.dataset.view);
for (const b of $('layer').children) b.onclick = () => setMode(b.dataset.mode);
for (const b of $('reviewfilter').children)
  b.onclick = () => {
    filter = b.dataset.kind;
    reviews();
  };
$('all').onclick = () => {
  filter = 'all';
  reviews();
  navigate('review');
};
$('reset').onclick = () => {
  idsOnly = null;
  $('filter').value = '';
  records();
};
$('filter').oninput = records;
const languageButton = $('report-lang');
languageButton.textContent = swarmPreferences.english ? '中文' : 'English';
languageButton.lang = swarmPreferences.english ? 'zh-CN' : 'en';
languageButton.onclick = () => {
  swarmPreferences.toggleLanguage();
  startReport();
};
swarmPreferences.themeButton($('theme'));
$('theme').onclick = () => {
  swarmPreferences.toggleTheme();
  swarmPreferences.themeButton($('theme'));
};
$('close').onclick = () => $('drawer').close();
$('drawer').onclick = (e) => {
  if (e.target === $('drawer') && e.clientX < $('drawer').getBoundingClientRect().left)
    $('drawer').close();
};
for (const id of ['plus', 'minus', 'fit'])
  $(id).onclick = () => {
    zoom = id === 'fit' ? 1 : Math.round((zoom + (id === 'plus' ? 0.2 : -0.2)) * 10) / 10;
    network();
    const v = $('canvas');
    v.scrollTo((v.scrollWidth - v.clientWidth) / 2, (v.scrollHeight - v.clientHeight) / 2);
  };
// Merge only matching review decisions. Never apply a partial or conflicting file.
function importMarks(data) {
  const shape = (obj, keys) =>
    obj &&
    typeof obj === 'object' &&
    !Array.isArray(obj) &&
    Object.keys(obj).length === keys.length &&
    keys.every((key) => Object.hasOwn(obj, key));
  const runs = reports.filter((run) => run.source !== 'mast');
  if (
    !shape(data, ['format', 'snapshots']) ||
    data.format !== 'marow.review.1' ||
    !Array.isArray(data.snapshots) ||
    data.snapshots.length !== runs.length
  )
    return 'mismatch';
  const additions = [];
  for (const [i, run] of runs.entries()) {
    const snapshot = data.snapshots[i];
    if (
      !shape(snapshot, ['digest', 'points']) ||
      snapshot.digest !== run.digest ||
      !Array.isArray(snapshot.points) ||
      snapshot.points.length !== run.points.length
    )
      return 'mismatch';
    for (const [j, point] of run.points.entries()) {
      const record = snapshot.points[j];
      if (
        !shape(record, ['rule', 'anchor', 'evidence', 'review']) ||
        record.rule !== point.rule ||
        record.anchor !== point.anchor ||
        !Array.isArray(record.evidence) ||
        record.evidence.length !== point.evidence.length ||
        record.evidence.some((value, k) => value !== point.evidence[k]) ||
        !['keep', 'skip', 'pending'].includes(record.review)
      )
        return 'mismatch';
      if (record.review === 'pending' || state(point) === record.review) continue;
      if (state(point) !== 'pending') return 'conflict';
      additions.push([point, record.review]);
    }
  }
  for (const [point, key] of additions) marks.set(point, key);
  return additions.length;
}
$('restore-review').onclick = () => $('review-file').click();
$('review-file').onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  e.target.value = '';
  const status = $('review-status');
  $('restore-review').disabled = true;
  let result = 'mismatch';
  try {
    if (file.size <= 8 * 1024 * 1024) {
      const data = JSON.parse(await file.text());
      if (listenerSignal.aborted) return;
      result = importMarks(data);
    }
  } catch {}
  if (listenerSignal.aborted) return;
  $('restore-review').disabled = false;
  const ok = typeof result === 'number';
  status.className = ok ? '' : 'bad';
  status.textContent = ok
    ? reportText('已合并复核标记，新增 ') + result
    : result === 'conflict'
      ? reportText('标记与本页冲突，未更改任何记录。')
      : reportText('无法导入。请选择同一份报告导出的复核 JSON（最多 8 MiB）。原标记未更改。');
  if (ok && r.source !== 'mast') reviews();
};
$('export').onclick = () => {
  const data = {
    format: 'marow.review.1',
    snapshots: reports
      .filter((run) => run.source !== 'mast')
      .map((x) => ({
        digest: x.digest,
        points: x.points.map((p) => ({
          rule: p.rule,
          anchor: p.anchor,
          evidence: p.evidence,
          review: state(p),
        })),
      })),
  };
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }),
  );
  const a = el('a');
  a.href = url;
  a.download = 'Swarmlab-review.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
  notify(reportText('已生成全部运行的复核索引'));
};
const publicGroup = el('optgroup');
publicGroup.label = reportText('MAST-Data · 公开基准实跑');
const demoGroup = el('optgroup');
demoGroup.label = reportText('仪表化示例 · 合成任务');
reports.forEach((x, i) => {
  if (x.source === 'mast') {
    const name = x.framework + ' · ' + (x.framework === 'ChatDev' ? x.run : x.run.slice(0, 8));
    publicGroup.append(new Option(name, String(i)));
    return;
  }
  const name = Object.hasOwn(friendly, x.source) ? friendly[x.source] : x.source;
  demoGroup.append(
    new Option(
      String(i + 1).padStart(2, '0') +
        '   /   ' +
        name +
        (x.outcome === 'failure' ? reportText(' · 失败') : ''),
      String(i),
    ),
  );
});
for (const group of [publicGroup, demoGroup]) if (group.children.length) $('run').append(group);
$('run').onchange = () => loadRun();
$('lab-nav').hidden = !labData.length;
const linkedRun = /^run-(\d+)$/.exec(initialRoute.name);
if (initialPage === 'lab' && reports.length)
  $('run').value = String(initialRoute.integer('run', 0, reports.length - 1, 0));
if (linkedRun && Number(linkedRun[1]) < reports.length)
  $('run').value = String(Number(linkedRun[1]));

if (viewState.run != null) $('run').value = viewState.run;
if (reports.length) {
  loadRun(viewState.publicTime);
  if (viewState.page && r.source !== 'mast') {
    mode = viewState.mode;
    zoom = viewState.zoom;
    filter = viewState.filter;
    idsOnly = viewState.idsOnly;
    $('filter').value = viewState.query;
    reviews();
    setMode(mode, false);
    zoom = viewState.zoom;
    selectTask(viewState.selected);
    if (page === 'home') refreshCharts();
    if (page === 'events') records();
  } else if (viewState.page === 'events') {
    idsOnly = viewState.idsOnly;
    $('filter').value = viewState.query;
    records();
  }
} else {
  $('nav').hidden = true;
  for (const b of $('nav').children) b.hidden = b.dataset.view !== 'lab';
}
if (labData.length && !reports.length) navigate('lab');
function refreshCharts() {
  if (r.source === 'mast') publicTimeline(publicRoles());
  else {
    network();
    timeline();
  }
}
window.addEventListener(
  'resize',
  () => {
    if (page === 'home' && r) refreshCharts();
  },
  { signal: listenerSignal },
);
return () => ({
  page,
  run: $('run').value,
  query: $('filter').value,
  marks,
  mode,
  zoom,
  filter,
  idsOnly,
  selected,
  publicTime,
  lab: labData.length ? openLab.state() : undefined,
});
