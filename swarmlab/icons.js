const $ = (id) => document.getElementById(id);
const paths = {
  grid: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  scan: 'M8 3H4a1 1 0 0 0-1 1v4m13-5h4a1 1 0 0 1 1 1v4M3 16v4a1 1 0 0 0 1 1h4m13-5v4a1 1 0 0 1-1 1h-4M8 12l3 3 5-6',
  list: 'M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5',
  timeline: 'M3 3v18h18M7 6h8M10 11h11M7 16h5',
  tree: 'M3 9h6v6H3zM15 3h6v6h-6zM15 15h6v6h-6zM9 12h3m3-6h-3v12h3',
  download: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  moon: 'M21 14A9 9 0 0 1 10 3 9 9 0 1 0 21 14Z',
  sun: 'M12 2v2m0 16v2M4 12H2m20 0h-2M5 5l1.4 1.4M19 5l-1.4 1.4M5 19l1.4-1.4M19 19l-1.4-1.4M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2',
  pulse: 'M2 12h5l3-9 4 18 3-9h5',
  wait: 'M5 3h14M5 21h14M6 3v4l5 5-5 5v4M18 3v4l-5 5 5 5v4',
  cube: 'M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5',
  pie: 'M10 3a9 9 0 1 0 11 11H10z M14 2v8h8a9 9 0 0 0-8-8Z',
  swap: 'M3 8h18l-5-5M21 16H3l5 5',
  shield: 'm12 2 8 3v6c0 5-4 9-8 11-4-2-8-6-8-11V5zM9 12l2 2 4-5',
  retry: 'M4 10a8 8 0 1 1 2 8M4 4v6h6',
  flag: 'M5 21V4c5-4 9 4 15 0v10c-6 4-10-4-15 0',
  warn: 'M12 8v5m0 3v.1M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0',
  ok: 'm5 12 5 5L20 7',
  next: 'm9 6 6 6-6 6',
  close: 'M6 6l12 12M18 6 6 18',
  bot: 'M5 7h14q2 0 2 2v9q0 2-2 2H5q-2 0-2-2V9q0-2 2-2ZM12 7V3H9M8 12v3m8-3v3M1 12v3m22-3v3',
  layers: 'M12 2 2 7l10 5 10-5zM2 12l10 5 10-5M2 17l10 5 10-5',
  chart: 'M3 19v-6m6 6V5m6 14V9m6 10V3',
  down: 'm6 9 6 6 6-6',
};
function svg(tag, attrs = {}) {
  const n = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
}
function icon(key) {
  const n = svg('svg', {
    width: 18,
    height: 18,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': 1.9,
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
    'aria-hidden': 'true',
  });
  n.append(svg('path', { d: paths[key] }));
  return n;
}
function el(tag, cls = '', content) {
  const e = document.createElement(tag);
  e.className = cls;
  if (content != null) e.textContent = content;
  return e;
}
function button(text, cls, fn) {
  const b = el('button', cls, text);
  b.onclick = fn;
  return b;
}
function symbol(k, cls = '') {
  const e = el('span', 'ico ' + cls);
  e.append(icon(k));
  return e;
}
const fmt = (n) =>
  n == null ? reportText('未知') : n < 1000 ? +n.toFixed(2) + ' ms' : +(n / 1000).toFixed(3) + ' s';
const colors = ['#715bee', '#2685df', '#12a58b', '#e69b36', '#dc6278', '#698090'];
const labels = {
  active: reportText('活动'),
  queue: reportText('排队'),
  dependency: reportText('等待前置'),
  resource: reportText('等待资源'),
  rate_limit: reportText('限流'),
  human: reportText('人工'),
  backoff: reportText('退避'),
  other: reportText('其他'),
  unknown: reportText('未知原因'),
};
const classes = { active: 'act', queue: 'que', backoff: 'retry' };
const issues = {
  estimated_usage: reportText('含估计用量'),
  billing_missing: reportText('缺实付账单'),
  quality_unknown: reportText('整体验收未知'),
  usage_missing: reportText('部分用量缺失'),
  sequence_gap: reportText('事件序号缺口'),
  coverage_unknown: reportText('覆盖范围未知'),
  wall_unknown: reportText('时间边界不完整'),
  clock_or_pair_unknown: reportText('区间或时钟无法确认'),
  handoff_incomplete: reportText('交接阶段缺失'),
  handoff_conflict: reportText('交接端点冲突'),
  dependency_unknown: reportText('依赖完整度未知'),
  dependency_cycle: reportText('依赖存在环'),
  activity_unobserved: reportText('没有活动证据'),
  decision_incomplete: reportText('可行集缺失'),
  excluded_edge: reportText('有边未显示'),
  orphan_dependency: reportText('依赖端点缺失'),
  orphan_call: reportText('请求缺失'),
  ambiguous_pair: reportText('配对不唯一'),
  activity_unmatched: reportText('活动端点不完整'),
  wait_unmatched: reportText('等待端点不完整'),
};
const verdict = {
  success: reportText('执行成功'),
  failure: reportText('执行失败'),
  unknown: reportText('未知'),
  pass: reportText('通过'),
  fail: reportText('不通过'),
  abstain: reportText('未判定'),
};
