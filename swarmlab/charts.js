const pct = (v) => Math.round(v * 100) + '%';
const byTask = (task) => r.events.filter((e) => e.task === task);
const activeFor = (t) => r.intervals.filter((i) => i.kind === 'active' && i.task === t);
function duration(t) {
  const a = activeFor(t).sort((a, b) => a.start - b.start);
  if (!a.length) return null;
  let end = 0,
    n = 0;
  for (const i of a) {
    n += Math.max(0, i.end - Math.max(end, i.start));
    end = Math.max(end, i.end);
  }
  return n;
}
function radial(v, cls) {
  const n = el('div', 'ring ' + cls, pct(v)),
    s = svg('svg', { viewBox: '0 0 60 60', 'aria-hidden': 'true' });
  const attrs = { cx: 30, cy: 30, r: 26, 'stroke-width': 6, fill: 'none' };
  s.append(
    svg('circle', { ...attrs, stroke: 'currentColor', opacity: 0.12 }),
    svg('circle', {
      ...attrs,
      stroke: 'currentColor',
      pathLength: 100,
      'stroke-dasharray': 100 * v + ' 100',
      transform: 'rotate(-90 30 30)',
      'stroke-linecap': v ? 'round' : 'butt',
    }),
  );
  n.append(s);
  return n;
}
function wave(w, h) {
  const steps = r.concurrency,
    max = Math.max(1, ...steps.map((a) => a[1]));
  const s = svg('svg', {
    viewBox: '0 0 ' + w + ' ' + h,
    preserveAspectRatio: 'none',
    role: 'img',
    'aria-label': reportText('并发峰值 ') + max,
  });
  let d = 'M0 ' + (h - 2);
  for (const [t, v] of steps) d += ' H' + (t / scale) * w + ' V' + (h - 2 - (v * (h - 5)) / max);
  d += ' H' + w;
  s.append(
    svg('path', { d: d + ' V' + h + ' H0 Z', fill: 'currentColor', opacity: 0.13 }),
    svg('path', {
      d,
      stroke: 'currentColor',
      'stroke-width': 2,
      'stroke-linejoin': 'round',
      fill: 'none',
    }),
  );
  return s;
}
function metrics() {
  const stats = $('stats');
  stats.replaceChildren();
  function card(name, k, tone, value, hint, graphic) {
    const c = el('div', 'metric'),
      head = el('div', 'metriclabel'),
      n = el('div', 'num'),
      m = el('div', 'mini ' + tone);
    const [v, unit] = value.split(' ');
    n.append(v);
    if (unit) n.append(el('span', 'unit', unit));
    head.append(symbol(k, tone), name);
    c.append(head, n, el('small', '', hint));
    if (graphic && v.length <= 6) {
      m.append(graphic);
      c.append(m);
    }
    stats.append(c);
  }
  const ratio = (a, tone) =>
    a != null && r.wall_ms > 0 && a <= r.wall_ms ? radial(a / r.wall_ms, tone) : null;
  const peak = r.concurrency.length ? Math.max(...r.concurrency.map((x) => x[1])) : reportText('未知');
  card(
    reportText('运行耗时'),
    'clock',
    'purple',
    fmt(r.wall_ms),
    reportText('并发峰值 ') + peak + ' · ' + r.tasks + reportText(' 个任务'),
    r.concurrency.length ? wave(96, 38) : null,
  );
  card(
    reportText('活动时间'),
    'pulse',
    'good',
    fmt(r.active_ms),
    reportText('累计工作 ') + fmt(r.labor_ms),
    ratio(r.active_ms, 'good'),
  );
  card(
    reportText('等待时间'),
    'wait',
    'gold',
    fmt(r.waiting_ms),
    reportText('已记录 ') + r.intervals.filter((i) => i.kind !== 'active').length + reportText(' 个等待区间'),
    ratio(r.waiting_ms, 'gold'),
  );
  card(
    reportText('已知 Token'),
    'cube',
    'blue',
    r.known_tokens?.toLocaleString('en-US') ?? reportText('未知'),
    reportText('用量覆盖 ') + r.usage_covered + ' / ' + r.model_calls + reportText(' 次调用'),
    r.model_calls ? radial(r.usage_covered / r.model_calls, 'blue') : null,
  );
}
function network() {
  const box = $('graph'),
    view = $('canvas'),
    handoff = mode === 'handoff';
  box.replaceChildren();
  box.style.width = '';
  box.style.height = '';
  const links = handoff
    ? r.handoffs.map((h) => [h.sender, h.recipient, h.evidence])
    : r.edges.map(([a, b, id]) => [a, b, [id]]);
  const ids = handoff ? [...new Set(links.flatMap((e) => e.slice(0, 2)).filter(Boolean))] : tasks;
  const rank = new Map(),
    rest = new Set(ids);
  while (rest.size && ids.length <= 45 && links.length <= 80) {
    const ready = [...rest].filter((id) => !links.some(([a, b]) => b === id && rest.has(a)));
    if (!ready.length) break;
    for (const id of ready) {
      rest.delete(id);
      rank.set(
        id,
        Math.max(0, ...links.filter((x) => x[1] === id).map((x) => (rank.get(x[0]) ?? -1) + 1)),
      );
    }
  }
  const fallback =
    rest.size ||
    new Set(links.map(([a, b]) => JSON.stringify([a, b]))).size !== links.length ||
    ids.length > 45 ||
    links.length > 80 ||
    links.some(([a, b]) => !rank.has(a) || !rank.has(b) || rank.get(b) - rank.get(a) > 1);
  $('graphnote').textContent =
    ids.length +
    (handoff ? reportText(' 个智能体 · ') : reportText(' 个任务 · ')) +
    links.length +
    (handoff ? reportText(' 次交接') : reportText(' 条依赖'));
  document.querySelector('.zoom').hidden = !!fallback || !ids.length;
  view.style.height = '';
  if (fallback) {
    box.append(el('div', 'empty', reportText('复杂关系或端点不完整，按记录列出')));
    for (const [a, b, e] of links)
      box.append(button((a || reportText('未知')) + ' → ' + (b || reportText('未知')), 'item', () => show(reportText('关系记录'), e)));
    if (!handoff) for (const t of ids) box.append(button(reportText('任务 ') + t, 'item', () => taskDetail(t)));
    return;
  }
  if (!ids.length) {
    box.append(el('div', 'empty', handoff ? reportText('未记录交接') : reportText('没有任务记录')));
    return;
  }
  const cols = Math.max(...rank.values()) + 1,
    groups = Array.from({ length: cols }, (_, i) => ids.filter((t) => rank.get(t) === i));
  const rows = Math.max(...groups.map((g) => g.length)),
    narrow = view.clientWidth < 540;
  const bw = narrow
      ? Math.min(164, Math.max(128, (view.clientWidth - 34) / Math.max(rows, 2)))
      : Math.min(176, Math.max(142, (view.clientWidth - 150) / cols)),
    bh = 68;
  if (narrow) view.style.height = Math.min(350, Math.max(205, cols * 104 + 4)) + 'px';
  const width = Math.max(
    view.clientWidth,
    narrow ? rows * (bw + 10) + 10 : cols * bw + (cols - 1) * 60 + 34,
  );
  const height = Math.max(view.clientHeight, narrow ? cols * 104 + 4 : rows * (bh + 25) + 14);
  const w = Math.max(view.clientWidth, width * zoom),
    h = Math.max(view.clientHeight, height * zoom);
  box.style.width = w + 'px';
  box.style.height = h + 'px';
  const art = svg('svg', { class: 'network', width: w, height: h, 'aria-hidden': 'true' });
  box.append(art);
  const pos = new Map();
  groups.forEach((group, j) =>
    group.forEach((id, i) => {
      const level = j - (cols - 1) / 2,
        offset = i - (group.length - 1) / 2;
      const x =
        w / 2 +
        (narrow
          ? offset * (bw + 10)
          : level * ((width - bw - Math.min(width * 0.12, 94)) / Math.max(1, cols - 1))) *
          zoom;
      const y =
        h / 2 + (narrow ? level * 104 : offset * Math.max(bh + 25, (height - 28) / rows)) * zoom;
      pos.set(id, [x, y]);
      const list = handoff ? r.events.filter((e) => e.actor === id) : byTask(id);
      const done = list.some((e) => e.kind === 'task.completed'),
        retry = !handoff && r.retries.some((x) => x.task === id);
      const b = button('', 'node', () =>
        handoff
          ? show(
              reportText('智能体 ') + id,
              list.map((e) => e.id),
            )
          : taskDetail(id),
      );
      Object.assign(b.style, {
        left: x - bw / 2 + 'px',
        top: y - bh / 2 + 'px',
        width: bw + 'px',
        height: bh + 'px',
        transform: 'scale(' + zoom + ')',
      });
      if (!handoff) b.dataset.task = id;
      const copy = el('div', 'copy'),
        role = list.find((e) => e.kind === 'task.started')?.actor;
      const title = handoff ? id : reportText('任务 ') + id,
        desc = handoff ? list.length + reportText(' 条事件') : (role || reportText('活动')) + ' · ' + fmt(duration(id));
      copy.append(el('b', '', title), el('small', '', desc));
      b.title = title + ' · ' + desc + (retry ? reportText(' · 有重试') : done ? reportText(' · 已完成') : '');
      b.append(symbol('bot', ['purple', 'blue', 'good', 'gold'][ids.indexOf(id) % 4]), copy);
      if (!handoff && (done || retry)) {
        const status = icon(retry ? 'retry' : 'ok');
        status.classList.add(retry ? 'gold' : 'good');
        b.append(status);
      }
      box.append(b);
    }),
  );
  for (const [a, b, e] of links) {
    const start = pos.get(a),
      end = pos.get(b);
    const [ax, y] = narrow ? [start[1], start[0]] : start,
      [bx, z] = narrow ? [end[1], end[0]] : end;
    const size = narrow ? bh : bw,
      x = ax + (size * zoom) / 2,
      u = bx - (size * zoom) / 2,
      m = (x + u) / 2;
    const d = 'M' + x + ' ' + y + ' C' + m + ' ' + y + ' ' + m + ' ' + z + ' ' + (u - 6) + ' ' + z;
    const stroke = handoff ? '#13a38c' : '#9386ed';
    const g = svg('g', { role: 'button', tabindex: 0, 'aria-label': a + ' → ' + b });
    g.style.cursor = 'pointer';
    if (narrow) g.setAttribute('transform', 'matrix(0 1 1 0 0 0)');
    g.append(
      svg('path', { d, stroke, 'stroke-width': 2, fill: 'none' }),
      svg('circle', { cx: x, cy: y, r: 3, fill: stroke }),
      svg('path', { d: 'M' + (u - 8) + ' ' + (z - 5) + 'l8 5-8 5Z', fill: stroke }),
      svg('path', { d, stroke: 'transparent', 'stroke-width': 16, fill: 'none' }),
    );
    g.onclick = () => show(a + ' → ' + b, e, handoff ? reportText('已记录的交接') : reportText('声明的完成到开始依赖'));
    g.onkeydown = (ev) => {
      if (['Enter', ' '].includes(ev.key)) {
        ev.preventDefault();
        g.onclick();
      }
    };
    art.append(g);
  }
  art.removeAttribute('aria-hidden');
  $('fit').textContent = pct(zoom);
  $('minus').disabled = zoom <= 0.6;
  $('plus').disabled = zoom >= 1.6;
  selectTask(selected);
}
function timeline() {
  const plot = $('plot'),
    steps = window.innerWidth < 600 ? 4 : 7;
  plot.replaceChildren();
  $('other').hidden = !r.intervals.some((i) => !classes[i.kind]);
  if (!r.intervals.length) {
    plot.append(el('div', 'empty', reportText('没有可计时的区间')));
    return;
  }
  function line(head, track, cls = 'lane') {
    const l = el('div', cls);
    l.append(head, track);
    plot.append(l);
    return l;
  }
  const axis = el('div', 'scale');
  for (let j = 0; j <= steps; j++) {
    const tick = el(
      'small',
      '',
      +((scale * j) / steps / (scale >= 1000 ? 1000 : 1)).toFixed(2) + (scale >= 1000 ? 's' : 'ms'),
    );
    tick.style.left = (j / steps) * 100 + '%';
    axis.append(tick);
  }
  line(el('span', 'spacer', reportText('任务')), axis, 'axis');
  function grid() {
    const track = el('div', 'track');
    for (let j = 0; j <= steps; j++) {
      const tick = el('div', 'gridline');
      tick.style.left = (j / steps) * 100 + '%';
      track.append(tick);
    }
    return track;
  }
  for (const t of tasks) {
    const tracks = [],
      ends = [];
    for (const i of r.intervals.filter((i) => i.task === t).sort((a, b) => a.start - b.start)) {
      let j = ends.findIndex((n) => n <= i.start);
      if (j < 0) {
        j = ends.length;
        const head = button('', 'tracklabel', () => taskDetail(t));
        const dot = el('i');
        dot.style.background = color(t);
        head.append(dot, el('span', '', reportText('任务 ') + t));
        head.title = t;
        tracks.push(grid());
        line(head, tracks[j]).dataset.task = t;
      }
      ends[j] = i.end;
      const title = reportText('任务 ') + t + ' · ' + (labels[i.kind] || i.kind) + ' ' + fmt(i.end - i.start);
      const b = button(
        ((i.end - i.start) / scale) * (plot.clientWidth * 0.84 - 49) >
          fmt(i.end - i.start).length * 7 + 5
          ? fmt(i.end - i.start)
          : '',
        'bar ' + (classes[i.kind] || 'more'),
        () => {
          selectTask(t);
          show(
            title,
            i.evidence,
            fmt(i.start) + ' → ' + fmt(i.end),
            r.points.find((p) => p.anchor === i.evidence[0]),
          );
        },
      );
      b.title = title;
      b.setAttribute('aria-label', title);
      b.style.left = (i.start / scale) * 100 + '%';
      b.style.width = ((i.end - i.start) / scale) * 100 + '%';
      tracks[j].append(b);
    }
    for (const e of byTask(t).filter(
      (e) => e.kind === 'attempt.failed' && e.at != null && e.at <= scale && tracks.length,
    )) {
      const b = button('!', 'marker', () => {
        selectTask(t);
        show(
          reportText('尝试失败 · ') + e.attempt,
          [e.id],
          '',
          r.points.find((p) => p.anchor === e.id),
        );
      });
      b.style.left = (e.at / scale) * 100 + '%';
      b.title = reportText('尝试失败 · ') + fmt(e.at);
      b.setAttribute('aria-label', b.title);
      tracks[0].append(b);
    }
  }
  if (r.concurrency.length) {
    const tr = grid();
    tr.classList.add('wave', 'purple');
    tr.append(wave(600, 40));
    line(el('div', 'spacer', reportText('并发数')), tr);
  }
  selectTask(selected);
}
function distribution() {
  const pie = $('pie');
  pie.replaceChildren();
  const pairs = tasks.map((t) => [t, duration(t)]).filter((x) => x[1] > 0);
  const total = pairs.reduce((a, x) => a + x[1], 0);
  if (!total) {
    pie.append(el('div', 'empty', reportText('没有正时长的活动记录')));
    return;
  }
  const donut = el('div', 'donut'),
    list = el('div', 'slices'),
    s = svg('svg', { viewBox: '0 0 100 100' });
  let offset = 0;
  for (const [t, d] of pairs) {
    const ratio = (d / total) * 100,
      gap = pairs.length === 1 ? 0 : Math.min(0.55, ratio / 10);
    const c = svg('circle', {
      cx: 50,
      cy: 50,
      r: 41,
      fill: 'none',
      stroke: color(t),
      'stroke-width': 12,
      pathLength: 100,
      'stroke-dasharray': ratio - gap + ' 100',
      'stroke-dashoffset': -offset,
      transform: 'rotate(-90 50 50)',
      'data-task': t,
    });
    const title = svg('title');
    title.textContent = reportText('任务 ') + t + ' · ' + fmt(d);
    c.append(title);
    c.onclick = () => taskDetail(t);
    s.append(c);
    offset += ratio;
    const b = button('', 'slice', () => taskDetail(t)),
      dot = el('i');
    dot.style.background = color(t);
    b.dataset.task = t;
    b.append(
      dot,
      el('span', '', reportText('任务 ') + t),
      el('b', '', fmt(d)),
      el('small', '', pct(d / total)),
    );
    list.append(b);
  }
  const center = el('div', 'center');
  center.append(el('b', '', fmt(total)), el('small', '', reportText('任务合计')));
  donut.append(s, center);
  pie.append(donut, list);
}
