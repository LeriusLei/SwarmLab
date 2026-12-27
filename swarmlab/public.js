let publicTime = false;
const mastBase = 'https://github.com/multi-agent-systems-failure-taxonomy/MAST';

function mastSource(event) {
  const link = el(
    'a',
    'source-link',
    event?.line
      ? reportText('查看原始日志第 ') + event.line + reportText(' 行 ↗')
      : reportText('查看原始数据 ↗'),
  );
  const path = r.path.split('/').map(encodeURIComponent).join('/');
  link.href =
    mastBase +
    '/blob/' +
    encodeURIComponent(r.revision) +
    '/' +
    path +
    (event?.line ? '#L' + event.line : '');
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}

function setPublicMode(enabled) {
  for (const id of ['public-home', 'public-review', 'public-head']) $(id).hidden = !enabled;
  for (const id of ['instrumented-home', 'instrumented-review', 'instrumented-head'])
    $(id).hidden = enabled;
  $('run-type').textContent = enabled ? reportText('公开基准实跑') : reportText('合成任务');
  $('filter').placeholder = enabled
    ? reportText('查找角色、记录类型或编号')
    : reportText('查找任务、智能体、事件或编号');
  $('export').hidden = enabled;
}

function publicNumber(n) {
  return n.toLocaleString('en-US');
}

function publicClock(e) {
  if (e.at != null) return fmt(e.at);
  const n = Number(e.id.slice(1));
  return swarmPreferences.english ? 'Event ' + n : '第 ' + n + ' 条';
}

function sourcePosition(e) {
  return e.line == null
    ? 'trajectory[' + e.index + ']'
    : swarmPreferences.english
      ? 'Line ' + e.line
      : '第 ' + e.line + ' 行';
}

function publicDetail(title, events) {
  const box = $('detail');
  $('detailname').textContent = title;
  box.replaceChildren();
  const lookup = button(
    reportText('查看相关事件（') + events.length + (swarmPreferences.english ? ') →' : '） →'),
    'text',
    () => {
      idsOnly = new Set(events.map((e) => e.id));
      $('filter').value = '';
      $('drawer').close();
      navigate('events');
    },
  );
  box.append(lookup);
  for (const e of events) {
    const card = el('div', 'fact');
    card.append(el('b', '', [e.id, reportText(e.kind), e.actor].filter(Boolean).join(' · ')));
    const meta = [publicClock(e), sourcePosition(e)];
    if (e.input != null)
      meta.push(
        publicNumber(e.input) +
          reportText(' 输入 / ') +
          publicNumber(e.output) +
          reportText(' 输出 Token'),
      );
    card.append(el('small', '', meta.join(' · ')), mastSource(e));
    box.append(card);
  }
  $('drawer').showModal();
  $('drawer').scrollTop = 0;
}

function publicRecords() {
  const filter = $('filter').value.trim().toLowerCase();
  const rows = $('rows');
  rows.replaceChildren();
  for (const e of r.events) {
    if (idsOnly && !idsOnly.has(e.id)) continue;
    if (
      ![e.id, e.actor, e.kind, reportLabels[e.kind], publicClock(e), sourcePosition(e)]
        .join(' ')
        .toLowerCase()
        .includes(filter)
    )
      continue;
    const tr = el('tr');
    const cells = [e.id, publicClock(e), reportText(e.kind), e.actor || '—'];
    for (const value of cells) tr.append(el('td', '', value));
    const link = el('td');
    link.append(button(sourcePosition(e), 'text', () => publicDetail(reportText(e.kind), [e])));
    tr.append(link);
    rows.append(tr);
  }
  $('none').hidden = rows.children.length > 0;
  $('eventcount').textContent = rows.children.length + ' / ' + r.events.length;
  $('reset').textContent = idsOnly ? reportText('退出证据筛选') : reportText('全部事件');
  $('scroll').scrollTop = 0;
}

function publicTimeline(roles) {
  const board = $('public-lanes');
  board.replaceChildren();
  $('by-time').setAttribute('aria-pressed', String(publicTime));
  $('by-turn').setAttribute('aria-pressed', String(!publicTime));
  $('public-axis').textContent = publicTime
    ? reportText('相对日志起点 · 秒级精度 · 密集圆点合并显示，点开可查各条时间')
    : reportText('按原始日志顺序排列 · 点开圆点可查每条记录');
  const scale = publicTime ? Math.max(1, ...r.events.map((e) => e.at ?? 0)) : r.events.length;
  const labelWidth = window.innerWidth <= 600 ? 146 : Math.max(165, board.clientWidth * 0.29 + 58);
  const minGap = (scale * 18) / Math.max(140, board.clientWidth - labelWidth);
  const header = el('div', 'public-lane axis');
  const ticks = el('div', 'public-track');
  const tickCount = 4;
  for (let step = 0; step <= tickCount; step++) {
    const fraction = step / tickCount;
    const label = publicTime
      ? Math.round((scale * fraction) / 1000) + ' s'
      : '#' + (1 + Math.round((scale - 1) * fraction));
    const tick = el('span', 'public-tick', label);
    tick.style.left = fraction * 100 + '%';
    ticks.append(tick);
  }
  header.append(el('span', '', reportText('角色 / 日志')), ticks);
  board.append(header);
  for (const [roleIndex, role] of [...roles, null].entries()) {
    const groups = new Map();
    let groupStart = -Infinity;
    for (const [index, e] of r.events.entries()) {
      if (e.actor !== role || (publicTime && e.at == null)) continue;
      const position = publicTime ? e.at : index + 1;
      if (position - groupStart >= minGap) {
        groupStart = position;
        groups.set(position, []);
      }
      groups.get(groupStart).push(e);
    }
    if (!groups.size) continue;
    const lane = el('div', 'public-lane');
    const label = role || reportText('运行日志');
    const track = el('div', 'public-track');
    for (const [pos, entries] of groups) {
      const title =
        label + ' · ' + publicClock(entries[0]) + ' · ' + entries.length + reportText(' 条记录');
      const dot = button(entries.length > 1 ? String(entries.length) : '', 'public-dot', () =>
        publicDetail(title, entries),
      );
      const ratio = publicTime ? pos / scale : (pos - 1) / Math.max(1, scale - 1);
      dot.style.left = ratio * 100 + '%';
      dot.style.background = role == null ? 'var(--sub)' : colors[roleIndex % colors.length];
      dot.title = title;
      dot.setAttribute('aria-label', title);
      track.append(dot);
    }
    lane.append(el('span', 'public-role-label', label), track);
    board.append(lane);
  }
}

function publicRoles() {
  return [...new Set(r.events.map((e) => e.actor).filter(Boolean))];
}

function renderPublic(preferredTime) {
  const all = r.events;
  const roles = publicRoles();
  const usage = all.filter((e) => e.input != null);
  const input = usage.reduce((sum, e) => sum + e.input, 0);
  const output = usage.reduce((sum, e) => sum + e.output, 0);
  const haveTime = all.some((e) => e.at != null);
  publicTime = haveTime && (preferredTime ?? true);
  $('by-time').hidden = !haveTime;
  $('by-turn').parentElement.hidden = !haveTime;
  $('by-time').onclick = () => {
    publicTime = true;
    publicTimeline(roles);
  };
  $('by-turn').onclick = () => {
    publicTime = false;
    publicTimeline(roles);
  };
  $('public-events').onclick = () => {
    idsOnly = null;
    $('filter').value = '';
    navigate('events');
  };
  $('public-annotation-link').onclick = () => navigate('review');

  const stats = $('public-stats');
  stats.replaceChildren();
  const metric = (key, tone, label, value, context) => {
    const header = el('div', 'metriclabel');
    header.append(symbol(key, tone), label);
    const card = el('div', 'metric');
    card.append(header, el('div', 'num', value), el('small', '', context));
    stats.append(card);
  };
  const time = haveTime ? fmt(Math.max(...all.map((e) => e.at ?? 0))) : reportText('未记录');
  metric('bot', 'purple', reportText('记录到的角色'), roles.length, r.framework);
  metric(
    'list',
    'blue',
    reportText('已提取事件'),
    all.length,
    reportText(r.benchmark) + ' · MAST-Data',
  );
  metric(
    'clock',
    'good',
    reportText('日志时间跨度'),
    time,
    haveTime ? reportText('日志起点至末条已提取记录') : reportText('按原始事件顺序展示'),
  );
  metric(
    'cube',
    'gold',
    reportText('已知 Token'),
    usage.length ? publicNumber(input + output) : reportText('未记录'),
    usage.length ? usage.length + reportText(' 份用量回执') : reportText('用量字段缺失'),
  );
  $('status').hidden = r.correct == null;
  $('status').className = r.correct === true ? 'good' : r.correct === false ? 'bad' : 'purple';
  $('status').textContent =
    r.correct === true
      ? reportText('基准答题正确')
      : r.correct === false
        ? reportText('基准答题错误')
        : r.framework;
  $('badge').textContent = r.annotations.length || '';
  $('badge').hidden = r.annotations.length === 0;

  const rolesBox = $('public-roles');
  rolesBox.replaceChildren();
  const max = Math.max(1, ...roles.map((role) => all.filter((e) => e.actor === role).length));
  for (const [index, role] of roles.entries()) {
    const matches = all.filter((e) => e.actor === role);
    const bar = meter(matches.length / max);
    bar.firstChild.style.background = colors[index % colors.length];
    const item = row(
      'bot',
      'purple',
      role,
      matches.length + reportText(' 条角色记录'),
      () => publicDetail(role, matches),
      el('b', '', matches.length),
    );
    item.querySelector('.copy').replaceChildren(el('b', '', role), bar);
    rolesBox.append(item);
  }

  const tokenBox = $('public-usage');
  tokenBox.replaceChildren();
  if (usage.length) {
    tokenBox.append(
      el(
        'p',
        'public-copy',
        reportText('输入 ') + publicNumber(input) + reportText(' · 输出 ') + publicNumber(output),
      ),
      meter(
        input + output ? input / (input + output) : 0,
        input + output ? output / (input + output) : 0,
      ),
      button(reportText('查看 ') + usage.length + reportText(' 份用量回执 →'), 'text', () =>
        publicDetail(reportText('模型用量回执'), usage),
      ),
    );
  } else tokenBox.append(el('p', 'public-copy', reportText('此轨迹未记录 Token 和费用。')));

  const annotations = $('public-annotations');
  const summary = $('public-annotation-summary');
  for (const box of [annotations, summary]) {
    box.replaceChildren();
    if (r.annotations.length) {
      for (const a of r.annotations) {
        const item = el('div', 'fact');
        item.append(el('b', '', swarmPreferences.english ? a.original : a.label));
        if (box === annotations && !swarmPreferences.english)
          item.append(el('small', '', a.original));
        box.append(item);
      }
    } else box.append(el('p', 'public-copy', reportText('此原始文件没有可展示的人工标注。')));
  }
  annotations.append(
    el(
      'p',
      'public-copy',
      reportText('标注以整条轨迹为单位。AG2 条目取自原始记录的 note.options。'),
    ),
    mastSource(),
  );
  const origin = $('public-origin');
  origin.replaceChildren(
    el('span', '', reportText('MAST 原始运行 · ') + reportText(r.benchmark) + ' · ' + r.run),
    mastSource(),
  );
  $('subtitle').textContent = reportText('Swarmlab · MAST 公开轨迹');
  $('digest').textContent = r.revision.slice(0, 12) + reportText(' · 原始文件 SHA-256 ') + r.digest;
}
