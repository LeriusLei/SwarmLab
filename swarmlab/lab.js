/* Interactive projection only. Scheduling and validation live in the Python runner. */
const openLab = (() => {
  const host = $('lab'),
    names = { fifo: reportText('先到先派'), tail: reportText('长路径优先') },
    policies = Object.keys(names);
  const number = (n) => n.toLocaleString('en-US'),
    ms = (ns) => (ns / 1e6).toFixed(2) + ' ms';
  const aid = (id) => 'A' + String(id + 1).padStart(4, '0');
  const txt = (s) => el('span', '', s);
  const add = (p, ...children) => {
    p.append(...children);
    return p;
  };
  const div = (cls, ...children) => add(el('div', cls), ...children);
  const note = (s) => el('p', 'lab-note', s);
  const heading = (name, k) => add(el('h2'), icon(k), txt(name));
  const panel = (name, k, control, ...body) =>
    add(el('section'), div('panelhead', heading(name, k), control), ...body);
  const select = (id, label, options, index, fn) => {
    const s = el('select');
    s.id = id;
    s.setAttribute('aria-label', label);
    options.forEach((t, i) => s.add(new Option(t, i)));
    s.selectedIndex = index;
    s.onchange = () => {
      fn(s.selectedIndex);
      $(id)?.focus({ preventScroll: true });
    };
    return s;
  };
  const seg = (id, options, index, fn) => {
    const s = div('seg');
    s.id = id;
    options.forEach((t, i) => {
      const b = button(t, '', () => fn(i));
      b.setAttribute('aria-pressed', String(index === i));
      s.append(b);
    });
    return s;
  };
  const metric = (k, label, value, tail, tone) =>
    div('lab-metric', symbol(k, tone), div('', txt(label), el('strong', '', value), note(tail)));
  const at = (run, budget) =>
    run.curve.filter((d) => d[0] <= Math.floor((run.cost * budget) / 100)).at(-1)?.[1];
  const str = (v) => (v == null ? reportText('未提交') : number(v));
  const previous = viewState.lab ?? {};
  const route = swarmPreferences.route();
  const fromLab = route.name === 'lab';
  const read = (key, min, max, fallback) =>
    fromLab ? route.integer(key, min, max, fallback) : fallback;
  let di = previous.di ?? read('dataset', 0, labData.length - 1, 0),
    pi = previous.pi ?? read('pair', 0, labData[di].pairs.length - 1, 0),
    budget = previous.budget ?? read('pct', 1, 100, labData[di].primary_pct ?? 25),
    mode = previous.mode ?? read('mode', 0, 2, 0),
    policy = previous.policy ?? (fromLab && route.args.get('policy') === 'fifo' ? 'fifo' : 'tail'),
    focus = previous.focus ?? read('agent', 1, labData[di].agents, 0) - 1,
    scope =
      previous.scope ??
      (fromLab && Object.hasOwn(labData[di].cases, route.args.get('scope'))
        ? route.args.get('scope')
        : null);
  if (!labData[di].pairs[pi].agents.length) pi = 0;
  if (focus < 0) focus = null;
  let d, pair, caseInfo, info, rows, byId, checkpoints;
  function bookmark(push = false) {
    if (!d || page !== 'lab') return;
    swarmPreferences.remember(
      'lab',
      {
        dataset: di,
        pair: pi,
        pct: budget,
        ...(comparing
          ? { compare: 1, tailW: weights[0], shortW: weights[1], fanW: weights[2] }
          : {}),
        policy,
        mode,
        agent: focus + 1,
        scope,
        run: reports.length ? $('run').value : null,
      },
      push,
    );
  }
  // A worker may finish early, but all rows in the wave become visible together.
  function commits(run, agents = info) {
    const result = [];
    let cost = 0,
      best = null;
    for (let i = 0; i < run.rows.length; i++) {
      const [id, wave] = run.rows[i];
      cost += agents[id][1];
      if (best == null || agents[id][3] < agents[best][3]) best = id;
      if (run.rows[i + 1]?.[1] !== wave) result.push({ cost, best });
    }
    return result;
  }
  function point(k) {
    const cap = Math.floor((pair[k].cost * budget) / 100);
    return checkpoints[k].findLast((x) => x.cost <= cap);
  }
  function updateBudgetStatus() {
    const primary = $('lab-primary');
    if (primary) {
      primary.textContent =
        (budget === d.primary_pct
          ? reportText('协议主预算 ')
          : reportText('探索性预算 · 恢复到 ')) +
        d.primary_pct +
        '%';
      primary.disabled = budget === d.primary_pct;
    }
    const status = $('lab-commit');
    if (!status) return;
    const spent = checkpoints[policy][byId[focus].wave].cost;
    const inCap = spent <= Math.floor((pair[policy].cost * budget) / 100);
    status.className = 'tag ' + (inCap ? 'good' : 'gold');
    status.textContent =
      (inCap ? reportText('预算内已提交') : reportText('超出当前预算')) + ' · ' + number(spent);
    $('lab-at-cap').disabled = !point(policy);
  }
  const color = (key) => (key === 'fifo' ? 'var(--primary)' : 'var(--green)');
  const pill = (k) => div('lab-key', el('i', 'lk-' + k), txt(names[k]));
  function table(head, lines) {
    const table = el('table', 'lab-table');
    table.append(add(el('thead'), add(el('tr'), ...head.map((s) => el('th', '', s)))));
    const body = el('tbody');
    for (const row of lines) body.append(add(el('tr'), ...row.map((cell) => add(el('td'), cell))));
    return add(table, body);
  }
  function save(name, content, type) {
    const url = URL.createObjectURL(new Blob([content], { type }));
    const a = el('a');
    a.href = url;
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  function committedAt(p, k) {
    if (!p.agents.length) return '';
    const cap = Math.floor((p[k].cost * budget) / 100);
    return commits(p[k], p.agents).findLast((x) => x.cost <= cap)?.cost ?? 0;
  }
  function download() {
    const cols = [
      'plan',
      'case',
      'seed',
      'order',
      'agents',
      'workers',
      'layers',
      'explore_pct',
      'policy',
      'optimum',
      'budget_pct',
      'budget_cap',
      'best_at_cap',
      'best_final',
      'wall_ns',
      'ready_to_chosen_p95_ns',
      'occupied_ns',
      'span_ns',
      'lower_bound_ns',
      'before_process_ns',
      'within_process_ns',
      'after_process_ns',
      'cpu_zero_rows',
      'committed_evaluations',
      'protocol_sha256',
      'archive_sha256',
      'primary_pct',
      'analysis_scope',
    ];
    const lines = d.pairs.flatMap((p) =>
      policies.map((k) => [
        d.digest,
        p.case,
        p.seed,
        p.first,
        d.agents,
        d.workers,
        d.layers,
        d.explore,
        k,
        d.cases[p.case].optimum,
        budget,
        Math.floor((p[k].cost * budget) / 100),
        at(p[k], budget) ?? '',
        at(p[k], 100),
        p[k].wall,
        p[k].wait95,
        p[k].busy,
        p[k].span,
        p[k].bound,
        ...p[k].idle,
        p[k].cpu_zeros,
        committedAt(p, k),
        d.protocol ?? '',
        d.archive_sha256 ?? '',
        d.primary_pct ?? '',
        d.primary_pct === budget ? 'primary' : 'exploratory',
      ]),
    );
    save(
      'Swarmlab-' +
        d.agents +
        '-' +
        d.workers +
        'w-' +
        budget +
        'pct-' +
        (d.protocol ?? d.digest).slice(0, 8) +
        '.csv',
      [cols, ...lines].map((row) => row.join(',')).join('\r\n'),
      'text/csv',
    );
  }
  function setPair(i) {
    pi = i;
    focus = null;
    render();
  }
  function curve() {
    const box = div('lab-curve'),
      graph = svg('svg', {
        viewBox: '0 0 680 224',
        role: 'img',
        'aria-label': reportText('横轴为已提交候选数占总量的比例，纵轴为当前最短工期，越低越好'),
      });
    const line = (x1, y1, x2, y2, stroke = 'var(--border)', more = {}) =>
      graph.append(svg('line', { x1, y1, x2, y2, stroke, ...more }));
    function label(x, y, value, anchor = 'middle', fill = 'var(--sub)') {
      const t = svg('text', { x, y, 'text-anchor': anchor, fill, 'font-size': 13 });
      t.textContent = value;
      graph.append(t);
    }
    const goal = caseInfo.optimum,
      top = Math.max(...policies.map((k) => pair[k].curve[0][1]));
    const step = Math.max(1, Math.ceil((top - goal) / 4)),
      x = (v) => 54 + v * 6.04,
      y = (v) => 182 - ((v - goal) * 38) / step;
    for (let i = 0; i <= 4; i++) {
      const v = goal + i * step;
      label(46, y(v) + 4, v, 'end');
      line(54, y(v), 658, y(v), i ? 'var(--border)' : 'var(--amber)', {
        'stroke-dasharray': i ? '3 4' : '6 4',
      });
      label(x(i * 25), 207, i * 25 + '%');
    }
    graph.append(
      svg('rect', {
        x: 54,
        y: 20,
        width: x(budget) - 54,
        height: 162,
        fill: 'var(--primary)',
        opacity: 0.042,
      }),
    );
    line(x(budget), 17, x(budget), 182, 'var(--sub)', { 'stroke-dasharray': '3 4' });
    label(
      x(budget),
      12,
      budget + reportText('% 预算'),
      budget > 85 ? 'end' : budget < 15 ? 'start' : 'middle',
    );
    for (const k of policies) {
      const series = pair[k];
      const path =
        series.curve
          .map(
            ([cost, v], i) =>
              (i ? 'H' : 'M') + x((100 * cost) / series.cost) + (i ? 'V' : ' ') + y(v),
          )
          .join(' ') + 'H658';
      graph.append(
        svg('path', {
          d: path,
          fill: 'none',
          stroke: color(k),
          'stroke-width': k === 'fifo' ? 3.6 : 2.7,
          'stroke-linejoin': 'round',
          'stroke-dasharray': k === 'fifo' ? 'none' : '7 3',
        }),
      );
      const score = at(series, budget);
      if (score != null)
        graph.append(
          svg('circle', {
            cx: x(budget),
            cy: y(score),
            r: k === 'fifo' ? 6 : 4,
            stroke: 'var(--panel)',
            'stroke-width': 1.5,
            fill: color(k),
          }),
        );
    }
    const keys = div(
      'lab-flex',
      ...policies.map((k) => add(pill(k), el('b', '', str(at(pair[k], budget))))),
      el('span', 'lab-goal', reportText('参考最优 ') + goal),
    );
    box.append(keys, graph);
    const range = el('input');
    range.type = 'range';
    range.min = 1;
    range.max = 100;
    range.value = budget;
    range.id = 'lab-budget';
    range.setAttribute('aria-label', reportText('搜索预算百分比'));
    range.oninput = () => {
      budget = Number(range.value);
      drawBudget();
    };
    range.onchange = () => bookmark();
    const wrap = div('lab-slider', range, el('b', '', budget + '%'));
    return panel(
      reportText('最短工期随搜索预算变化'),
      'pulse',
      txt(reportText('工期越短越好')),
      box,
      wrap,
      note(reportText('横轴为候选评估数占比，只计完整提交的批次。拖动滑块调整预算。')),
    );
  }
  function paired() {
    const win = [0, 0, 0];
    let missing = 0;
    for (const p of d.pairs) {
      const a = at(p.fifo, budget),
        b = at(p.tail, budget);
      if (a == null || b == null) missing++;
      else win[a === b ? 1 : a < b ? 0 : 2]++;
    }
    const tally = div(
      'lab-tally',
      ...[reportText('先到先派胜'), reportText('持平'), reportText('长路径胜')].map((t, i) =>
        div('', el('strong', '', win[i]), txt(t)),
      ),
    );
    const band = div('lab-band');
    win.forEach((v, i) => {
      const b = el('i', ['lk-fifo', 'lk-equal', 'lk-tail'][i]);
      b.style.flex = v;
      band.append(b);
    });
    const body = div(
      'lab-paired',
      band,
      tally,
      note(
        reportText('全部 ') +
          d.pairs.length +
          reportText(' 对 · ') +
          (missing
            ? reportText('双方未齐 ') + missing + reportText(' 对')
            : reportText('按算例和种子配对')) +
          reportText(' · 描述性统计'),
      ),
    );
    const spent = (k) => number(point(k)?.cost ?? 0);
    const first = (k) => Math.ceil((100 * checkpoints[k][0].cost) / pair[k].cost) + '%';
    const selected = table(
      [reportText('本组实测'), reportText('先到先派'), reportText('长路径优先')],
      [
        [reportText('已提交评估数'), ...policies.map(spent)],
        ...(policies.some((k) => !point(k))
          ? [[reportText('首次提交所需预算'), ...policies.map(first)]]
          : []),
        [reportText('总耗时'), ...policies.map((k) => ms(pair[k].wall))],
        [reportText('等待 P95'), ...policies.map((k) => ms(pair[k].wait95))],
        [
          reportText('进程占用率'),
          ...policies.map(
            (k) => ((pair[k].busy * 100) / (pair[k].wall * d.workers)).toFixed(1) + '%',
          ),
        ],
      ],
    );
    return panel(
      reportText('同预算配对结果'),
      'swap',
      el('span', 'tag purple', budget + '%'),
      body,
      selected,
      note(reportText('耗时与占用率按完整运行计。等待从就绪算到选中。')),
    );
  }
  const local = (zh, en) => (swarmPreferences.english ? en : zh);
  let comparing = previous.comparing ?? !!read('compare', 0, 1, 0);
  const weights =
    previous.weights ?? ['tailW', 'shortW', 'fanW'].map((k, i) => read(k, 0, 10, [5, 2, 3][i]));
  function strategyPanel() {
    const details = el('details', 'strategy'),
      controls = div('lab-flex');
    details.id = 'strategy';
    details.open = comparing;
    const summary = el(
      'summary',
      '',
      local('自定义派发策略与统计检验', 'Dispatch sandbox & statistical checks'),
    );
    details.append(summary, controls, div('strategy-body'));
    details.ontoggle = () => {
      if (comparing === details.open || !details.isConnected) return;
      comparing = details.open;
      if (comparing) drawStrategy();
      bookmark();
    };
    [
      local('长路径', 'Long path'),
      local('短作业', 'Short job'),
      local('后继数', 'Fan-out'),
    ].forEach((name, i) => {
      const input = el('input'),
        value = el('output', '', String(weights[i]));
      Object.assign(input, { type: 'range', min: 0, max: 10, value: weights[i] });
      input.setAttribute('aria-label', name);
      input.oninput = () => {
        weights[i] = +input.value;
        value.textContent = input.value;
        drawStrategy();
        bookmark();
      };
      controls.append(add(el('label'), txt(name), input, value));
    });
    const capSlider = el('input');
    Object.assign(capSlider, {
      id: 'replay-budget',
      type: 'range',
      min: 1,
      max: 100,
      value: budget,
    });
    capSlider.oninput = () => {
      $('lab-budget').value = capSlider.value;
      $('lab-budget').oninput();
    };
    capSlider.onchange = () => bookmark();
    controls.append(
      add(el('label'), txt(local('预算', 'Budget')), capSlider, el('output', '', budget + '%')),
    );
    return details;
  }
  function drawStrategy() {
    if (!comparing) return;
    $('replay-budget').value = budget;
    $('replay-budget').nextSibling.textContent = budget + '%';
    const cap = Math.floor((pair.fifo.cost * budget) / 100);
    const labels = [
      'FIFO',
      names.tail,
      local('短作业优先', 'Shortest job'),
      local('自定义', 'Custom'),
    ];
    const runs = [[0, 0, 0], [1, 0, 0], [0, 1, 0], weights].map((w) => ({
      ...replaySchedule(info, d.workers, cap, w),
      w,
    }));
    const source = d.archive_sha256 || d.digest;
    const prefix = 'swarmlab-' + pair.case + '-' + pair.seed + '-' + budget;
    const goal = caseInfo.optimum;
    const result = table(
      [
        local('推算策略', 'Replay'),
        local('已提交智能体', 'Agents'),
        local('评估数', 'Evaluations'),
        local('最短工期', 'Makespan'),
        local('偏离最优', 'Gap'),
      ],
      runs.map((r, i) => [
        labels[i],
        number(r.count),
        number(r.used),
        str(r.best),
        r.best == null ? '—' : ((100 * (r.best - goal)) / goal).toFixed(2) + '%',
      ]),
    );
    const fig = svg('svg', {
      viewBox: '0 0 620 246',
      role: 'img',
      'aria-label': local(
        '各策略偏离最优值，越短越好',
        'Gap to optimum by policy, lower is better',
      ),
    });
    const label = (x, y, s, size = 14) => {
      const node = svg('text', {
        x,
        y,
        'font-size': size,
        fill: '#302818',
        'font-family': 'Arial, sans-serif',
      });
      node.textContent = s;
      fig.append(node);
    };
    fig.append(svg('rect', { width: 620, height: 246, rx: 12, fill: '#fffbef' }));
    label(
      16,
      25,
      local('推算 · 偏离最优值 (%)', 'Replay · Gap to optimum (%)') +
        '    ' +
        pair.case.toUpperCase() +
        ' / ' +
        pair.seed +
        '    ' +
        budget +
        '%    W=' +
        d.workers,
      16,
    );
    const max = Math.max(1, ...runs.map((r) => (r.best ?? goal) - goal));
    runs.forEach((r, i) => {
      const y = 56 + i * 40;
      label(16, y, labels[i]);
      fig.append(
        svg('rect', {
          x: 140,
          y: y - 14,
          width: (350 * Math.max(0, (r.best ?? goal) - goal)) / max,
          height: 18,
          rx: 3,
          fill: ['#3e372d', '#c28712', '#88765a', '#ffca28'][i],
        }),
      );
      label(504, y, r.best == null ? '—' : ((100 * (r.best - goal)) / goal).toFixed(2) + '%');
    });
    label(
      16,
      222,
      'Swarmlab   /   ' +
        source.slice(0, 12) +
        '   /   ' +
        local('评估上限 ', 'Cap ') +
        cap +
        '   /   ' +
        local('权重 ', 'Weights ') +
        weights.join(' · '),
      13,
    );
    const svgBtn = button(local('下载图表 SVG', 'Figure SVG'), '', () =>
      save(prefix + '.svg', new XMLSerializer().serializeToString(fig), 'image/svg+xml'),
    );
    const downloadReplay = button(local('推算 CSV', 'Replay CSV'), '', () =>
      save(
        prefix + '.csv',
        [
          'source,case,seed,workers,cap_pct,cap,policy,tail,short,fanout,agents,spent,makespan,optimum',
          ...runs.map((r, i) =>
            [
              source,
              pair.case,
              pair.seed,
              d.workers,
              budget,
              cap,
              ['fifo', 'tail', 'short', 'custom'][i],
              ...r.w,
              r.count,
              r.used,
              r.best,
              goal,
            ].join(','),
          ),
        ].join('\r\n'),
        'text/csv',
      ),
    );
    const stats = seedEvidence(d, (r) => at(r, budget));
    const fmt = (v) => (v == null ? '—' : v.toFixed(3));
    const status = local(
      '实测 · 全部算例 · 长路径减先到，单位为百分点',
      'Measured · All cases · Critical path minus FIFO in pp',
    );
    const ci = stats.ci
      ? '[' + stats.ci.map(fmt).join(', ') + ']'
      : local('完整种子不足 6 个', 'Need ≥6 complete seeds');
    const downloadSeeds = button(local('种子 CSV', 'Seeds CSV'), '', () =>
      save(
        prefix + '-all-cases.csv',
        [
          'source,pct,seed,mean_delta_pp,complete_seeds,median_pp,sign_p,low95,high95',
          ...stats.rows.map((row) =>
            [
              source,
              budget,
              ...row,
              stats.n,
              stats.median,
              stats.p,
              ...(stats.ci || [null, null]),
            ].join(','),
          ),
        ].join('\r\n'),
        'text/csv',
      ),
    );
    $('strategy').lastChild.replaceChildren(
      note(
        local(
          '单对推算 · 按图内最大值归一化，优先级 = 加权路径长度 − 加权工时 + 加权后继数。整批提交，无随机探索，不估算耗时。',
          'Single-pair replay · Weighted path − work + fan-out, each scaled by its graph maximum. Whole batches, no exploration or timing estimates.',
        ),
      ),
      div(
        'layout',
        div('strategy-plot', fig),
        div('strategy-table', result, div('lab-flex', svgBtn, downloadReplay)),
      ),
      div('lab-flex between', el('strong', '', status), downloadSeeds),
      div(
        'lab-flex',
        txt(local('完整种子 ', 'Complete seeds ') + stats.n + '/' + stats.rows.length),
        txt(local('中位数 ', 'Median ') + fmt(stats.median)),
        txt(local('95% 区间 ', '95% CI ') + ci),
        txt(
          local('双侧符号检验 ', 'Sign test ') +
            (stats.neg + stats.pos) +
            ' · p = ' +
            (stats.p == null ? '—' : Number(stats.p.toPrecision(4))),
        ),
      ),
      note(
        local(
          '每个种子内等权平均各算例的归一化差值。缺一整组剔除。双侧符号检验排除零差，区间保留零差。假设种子独立同分布。预算扫描未经多重校正，仅供探索。',
          'Equal case weights per seed. Incomplete blocks excluded. Exact two-sided sign test drops ties, median interval retains them. Assumes IID seeds. Budget scans are exploratory and unadjusted.',
        ),
      ),
    );
  }

  function drawBudget() {
    drawStrategy();
    const zone = $('lab-comparison'),
      slider = $('lab-budget');
    if (slider) {
      const newCurve = curve();
      zone.firstChild.querySelector('.lab-curve').replaceWith(newCurve.querySelector('.lab-curve'));
      slider.nextSibling.textContent = budget + '%';
      zone.lastChild.replaceWith(paired());
    } else zone.append(curve(), paired());
    $('lab-cap').textContent =
      number(Math.floor((pair.fifo.cost * budget) / 100)) +
      ' / ' +
      number(pair.fifo.cost) +
      reportText(' 个候选');
    listPairs();
    updateBudgetStatus();
  }
  function listPairs() {
    const list = $('lab-pairs');
    list.replaceChildren();
    list.append(
      table(
        [
          reportText('算例'),
          reportText('种子'),
          reportText('先到先派'),
          reportText('长路径优先'),
          reportText('最终工期'),
          reportText('先运行'),
          reportText('明细'),
        ],
        d.pairs.map((p, i) => [
          p.case.toUpperCase(),
          p.seed,
          str(at(p.fifo, budget)),
          str(at(p.tail, budget)),
          at(p.fifo, 100),
          names[p.first],
          p.agents.length
            ? button(pi === i ? reportText('当前组') : reportText('查看'), 'text', () => {
                setPair(i);
                $('lab-filter').scrollIntoView();
              })
            : reportText('仅汇总'),
        ]),
      ),
    );
  }
  function inspect() {
    const target = $('lab-detail'),
      node = info[focus],
      r = byId[focus];
    const [pa, work, tail, score] = node;
    const gain = pa.length ? Math.min(...pa.map((i) => info[i][3])) - score : null;
    const parents = div(
      'lab-flex',
      txt(pa.length ? reportText('上游方案') : reportText('独立初始搜索')),
      ...pa.map((i) => button(aid(i) + ' · ' + info[i][3], 'text', () => choose(i))),
    );
    const head = div(
      'lab-flex',
      el('strong', '', aid(focus)),
      el('span', 'tag purple', reportText('第 ') + (r.wave + 1) + reportText(' 批')),
      txt(reportText('进程 ') + (r.worker + 1)),
    );
    const items = div('lab-inspect');
    const fields = [
      [reportText('工期'), score],
      [reportText('较最佳上游缩短'), gain ?? '—'],
      [reportText('可选智能体'), number(r.options)],
      [reportText('被选概率'), (r.prob * 100).toFixed(3) + '%'],
      [reportText('候选评估数'), work],
      [reportText('剩余最长路径工作量'), tail],
      [reportText('就绪至选中'), ms(r.chosen - r.ready)],
      [reportText('执行'), ms(r.end - r.start)],
      [reportText('选中至开工'), ms(r.start - r.chosen)],
      [reportText('完工至提交'), ms(r.commit - r.end)],
    ];
    for (const [key, v] of fields) items.append(div('', txt(key), el('b', '', v)));
    target.replaceChildren(head, parents, items);
    const status = el('span');
    status.id = 'lab-commit';
    head.append(status);
    const best = button(reportText('定位完整运行最优'), 'text', () => choose(bestAgent()));
    const atCap = button(reportText('定位预算内最优'), 'text', () => {
      const result = point(policy);
      if (result) choose(result.best);
    });
    atCap.id = 'lab-at-cap';
    const choice = el('input');
    choice.type = 'number';
    choice.min = 1;
    choice.max = d.agents;
    choice.value = focus + 1;
    choice.setAttribute('aria-label', reportText('按智能体编号跳转'));
    choice.onchange = () => {
      if (choice.checkValidity() && choice.value) choose(+choice.value - 1);
      else choice.value = focus + 1;
    };
    target.append(div('lab-flex', txt(reportText('编号')), choice, atCap, best));
    updateBudgetStatus();
    gantt();
  }
  function bestAgent() {
    return rows.reduce((a, b) => (info[a.id][3] <= info[b.id][3] ? a : b)).id;
  }
  function choose(i) {
    focus = i;
    paint();
    inspect();
    bookmark();
  }
  function paint() {
    const map = $('lab-map');
    map.replaceChildren();
    const width = d.agents / d.layers;
    const count = Math.min(1024, d.agents);
    // Bounded page even for very wide layers.
    const start = Math.floor(focus / count) * count,
      end = Math.min(d.agents, start + count);
    const grid = div('lab-tiles');
    grid.id = 'lab-tiles';
    grid.tabIndex = 0;
    grid.setAttribute('role', 'slider');
    grid.setAttribute('aria-label', reportText('选取智能体，方向键移动'));
    grid.setAttribute('aria-valuemin', 1);
    grid.setAttribute('aria-valuemax', d.agents);
    grid.setAttribute('aria-valuenow', focus + 1);
    const values = info.map(([pa, , , score], i) =>
      mode === 0
        ? (byId[i].chosen - byId[i].ready) / 1e6
        : mode === 1
          ? score
          : pa.length
            ? Math.min(...pa.map((j) => info[j][3])) - score
            : 0,
    );
    const low = Math.min(...values),
      high = Math.max(...values),
      range = high - low || 1;
    const unit = (v) => (mode === 0 ? v.toFixed(1) + ' ms' : String(v));
    const palette = mode === 2 ? 'var(--green)' : 'var(--primary)';
    const cols = count > 256 ? 64 : count > 64 ? 32 : count > 32 ? 16 : count > 16 ? 8 : 4;
    grid.style.setProperty('--cols', cols);
    for (let i = start; i < end; i++) {
      const cell = el('span', 'lab-tile');
      cell.dataset.i = i;
      if (i === focus) cell.classList.add('is-picked');
      else if (info[focus][0].includes(i)) cell.classList.add('is-parent');
      const alpha = 8 + (92 * (values[i] - low)) / range;
      cell.style.background = 'color-mix(in srgb, ' + palette + ' ' + alpha + '%, var(--panel))';
      cell.title =
        aid(i) +
        reportText(' · 第 ') +
        (Math.floor(i / width) + 1) +
        reportText(' 层 · ') +
        unit(values[i]);
      grid.append(cell);
    }
    grid.setAttribute('aria-valuetext', grid.querySelector('.is-picked').title);
    grid.onkeydown = (e) => {
      const cols = getComputedStyle(grid).gridTemplateColumns.split(' ').length;
      const positions = {
        ArrowRight: focus + 1,
        ArrowLeft: focus - 1,
        ArrowDown: focus + cols,
        ArrowUp: focus - cols,
        Home: 0,
        End: d.agents - 1,
      };
      if (!Object.hasOwn(positions, e.key)) return;
      e.preventDefault();
      choose(Math.max(0, Math.min(d.agents - 1, positions[e.key])));
      $('lab-tiles').focus({ preventScroll: true });
    };
    grid.onclick = (e) => {
      if (e.target.dataset.i != null) {
        choose(Number(e.target.dataset.i));
        $('lab-tiles').focus({ preventScroll: true });
      }
    };
    const ramp = el('span', 'lab-ramp');
    ramp.style.background = 'linear-gradient(90deg,var(--soft),' + palette + ')';
    const pages = div('lab-flex');
    if (d.agents > count) {
      const switcher = select(
        'lab-group',
        reportText('智能体区段'),
        Array.from(
          { length: Math.ceil(d.agents / count) },
          (_, i) => aid(i * count) + ' – ' + aid(Math.min(d.agents, (i + 1) * count) - 1),
        ),
        Math.floor(focus / count),
        (i) => choose(i * count),
      );
      pages.append(switcher);
    } else pages.append(txt(aid(start) + ' – ' + aid(end - 1)));
    const legend = div('lab-flex', txt(unit(low)), ramp, txt(unit(high)));
    map.append(
      div('lab-flex between', pages, legend),
      grid,
      note(
        reportText('按编号逐行排列 · 橙框为当前智能体，蓝框为同页上游。点击色块查看记录。') +
          (mode === 2 ? reportText(' 初始搜索按 0 显示。') : ''),
      ),
    );
  }
  function gantt() {
    const box = $('lab-gantt'),
      [, , , score, seq] = info[focus],
      jobs = caseInfo.jobs,
      n = jobs.length;
    const lines = jobs.map((_, i) => div('lab-machine', txt('M' + (i + 1)), div('lab-track')));
    const finish = new Array(n).fill(0),
      machine = finish.slice(),
      next = finish.slice();
    for (const s of seq) {
      const j = Number(s),
        [m, duration] = jobs[j][next[j]++],
        begin = Math.max(finish[j], machine[m]);
      finish[j] = machine[m] = begin + duration;
      const op = el('span', 'lab-op');
      op.style.left = (100 * begin) / score + '%';
      op.style.width = (100 * duration) / score + '%';
      op.style.background = 'hsl(' + ((j * 137 + 245) % 360) + ' 58% 51%)';
      op.title =
        reportText('工件 ') +
        (j + 1) +
        reportText(' · 工序 ') +
        next[j] +
        ' · ' +
        begin +
        ' – ' +
        finish[j];
      lines[m].lastChild.append(op);
    }
    const legends = jobs.map((_, j) => {
      const dot = el('i', '');
      dot.style.background = 'hsl(' + ((j * 137 + 245) % 360) + ' 58% 51%)';
      return div('lab-key', dot, txt('J' + (j + 1)));
    });
    box.replaceChildren(
      div(
        'lab-flex between',
        el('strong', '', aid(focus) + reportText(' · 工期 ') + score),
        txt(reportText('距参考最优 +') + ((score / caseInfo.optimum - 1) * 100).toFixed(1) + '%'),
      ),
      div('lab-gantt-grid', ...lines),
      div('lab-flex', ...legends),
      note(
        reportText('每行是一台机器，颜色对应工件。横轴为算例时间 0 – ') +
          score +
          reportText('，与本机毫秒分开。'),
      ),
    );
  }

  function capacity() {
    const labels = [
      reportText('执行'),
      reportText('首个开工前'),
      reportText('批内空闲'),
      reportText('最后完工后'),
    ];
    const palette = ['var(--green)', 'var(--primary)', 'var(--amber)', 'var(--blue)'];
    const content = div('lab-inside');
    for (const k of policies) {
      const run = pair[k],
        den = run.wall * d.workers,
        bar = div('lab-band'),
        legend = div('lab-flex');
      const items = [run.busy, ...run.idle];
      items.forEach((value, i) => {
        const fraction = value / den;
        const key = el('i'),
          segment = el('i');
        segment.style.flex = value;
        segment.style.background = key.style.background = palette[i];
        bar.append(segment);
        legend.append(
          div('lab-key', key, txt(labels[i] + ' ' + (fraction * 100).toFixed(1) + '%')),
        );
      });
      content.append(div('lab-flex between', pill(k), txt(ms(run.wall))), bar, legend);
    }
    content.append(
      note(
        reportText('按每批从上次提交到本次提交的进程容量分解。批内空闲包括错峰开工与提前完工。'),
      ),
    );
    const data = table(
      [reportText('观测量'), reportText('先到先派'), reportText('长路径优先')],
      [
        [reportText('依赖路径'), ...policies.map((k) => ms(pair[k].span))],
        [reportText('工作量 / 进程数'), ...policies.map((k) => ms(pair[k].busy / d.workers))],
        [reportText('工期下界'), ...policies.map((k) => ms(pair[k].bound))],
        [
          reportText('实际 / 下界'),
          ...policies.map((k) =>
            pair[k].bound ? (pair[k].wall / pair[k].bound).toFixed(2) + ' ×' : '—',
          ),
        ],
      ],
    );
    const group = div(
      'layout lab-capacity',
      panel(reportText('进程容量分解'), 'pie', txt(reportText('完整运行')), content),
      panel(
        reportText('派发工期下界'),
        'clock',
        txt(reportText('固定执行时长')),
        data,
        note(
          reportText(
            '取依赖路径与单位进程工作量中的较大值。忽略通信和同步，差距不能直接当作可节省的时间。',
          ),
        ),
      ),
    );
    return group;
  }
  function loadRows() {
    rows = pair[policy].rows.map((row) =>
      Object.fromEntries(d.columns.map((key, i) => [key, row[i]])),
    );
    byId = [];
    for (const r of rows) byId[r.id] = r;
    if (focus === null) focus = point(policy)?.best ?? bestAgent();
  }
  function render() {
    d = labData[di];
    pair = d.pairs[pi];
    info = pair.agents;
    caseInfo = d.cases[pair.case];
    checkpoints = Object.fromEntries(policies.map((k) => [k, commits(pair[k])]));
    loadRows();
    const workers = (n) =>
      n + (swarmPreferences.english && n === 1 ? ' worker' : reportText(' 个工作进程'));
    const dataChoice = select(
      'lab-dataset',
      reportText('实验档案'),
      labData.map(
        (x, i) =>
          number(x.agents) +
          reportText(' 智能体 · ') +
          x.pairs.length +
          (swarmPreferences.english && x.pairs.length === 1
            ? ' paired run'
            : reportText(' 对实验')) +
          (x.protocol ? ' · ' + workers(x.workers) : ''),
      ),
      di,
      (i) => {
        di = i;
        if (labData[di].primary_pct) budget = labData[di].primary_pct;
        scope = null;
        setPair(0);
      },
    );
    dataChoice.hidden = labData.length === 1;
    const dl = button(reportText('导出配对 CSV'), 'primary', download);
    dl.id = 'lab-download';
    dl.prepend(icon('download'));
    const title = div(
      'lab-title',
      div(
        'lab-flex',
        el('h1', '', reportText('调度实验台')),
        el('span', 'tag good', reportText('本机实测 · 算法智能体')),
      ),
      div('lab-flex', dataChoice, dl),
    );
    if (d.protocol && d.study_id) {
      const back = document.querySelector('.return-home');
      back.textContent = reportText('← 调度对照');
      back.href =
        'RESEARCH.html' + swarmPreferences.fragment('study', { archive: d.study_id, scope });
      swarmPreferences.apply();
    }
    const summary = div(
      'lab-summary',
      metric(
        'bot',
        reportText('每次运行'),
        number(d.agents) + reportText(' 个智能体'),
        d.layers + reportText(' 层依赖 · ') + workers(d.workers),
        'purple',
      ),
      metric(
        'swap',
        reportText('配对实验'),
        d.pairs.length + reportText(' 对'),
        Object.keys(d.cases).length +
          reportText(' 个算例 · ') +
          d.explore +
          reportText('% 随机探索'),
        'blue',
      ),
      metric(
        'tree',
        reportText('已校验派发'),
        number(d.pairs.length * d.agents * 2),
        number(d.links) + reportText(' 次方案传递'),
        'good',
      ),
      metric(
        'flag',
        reportText('候选方案评估'),
        number(d.work),
        reportText('含重复候选 · 按实际次数计'),
        'gold',
      ),
    );
    const cases = Object.keys(d.cases).filter((c) =>
      d.pairs.some((p) => p.case === c && p.agents.length),
    );
    const choices = d.pairs.filter((p) => p.case === pair.case && p.agents.length);
    const c = select(
      'lab-case',
      reportText('调度算例'),
      cases.map((c) => c.toUpperCase()),
      cases.indexOf(pair.case),
      (i) => {
        const options = d.pairs.filter((p) => p.case === cases[i] && p.agents.length);
        setPair(d.pairs.indexOf(options.find((p) => p.seed === pair.seed) || options[0]));
      },
    );
    const s = select(
      'lab-seed',
      reportText('随机种子'),
      choices.map((p) => reportText('种子 ') + p.seed),
      choices.indexOf(pair),
      (i) => setPair(d.pairs.indexOf(choices[i])),
    );
    const cap = txt('');
    cap.id = 'lab-cap';
    const filter = div(
      'lab-flex between',
      div(
        'lab-flex',
        c,
        s,
        txt(
          caseInfo.jobs.length +
            reportText(' 工件 × ') +
            caseInfo.jobs.length +
            reportText(' 机器'),
        ),
      ),
      cap,
    );
    filter.id = 'lab-filter';
    if (d.primary_pct) {
      const primary = button('', 'lab-primary', () => {
        budget = d.primary_pct;
        $('lab-budget').value = budget;
        drawBudget();
        bookmark();
      });
      primary.id = 'lab-primary';
      filter.replaceChild(div('lab-flex', primary), cap);
      primary.parentElement.append(cap);
    }
    const comparison = div('layout');
    comparison.id = 'lab-comparison';
    const list = el('details', 'lab-fold');
    const scroll = div('lab-scroll');
    scroll.id = 'lab-pairs';
    list.append(
      el(
        'summary',
        '',
        reportText('逐对查看 · ') + d.pairs.length + reportText(' 个算例与种子组合'),
      ),
      scroll,
    );
    const map = div('lab-inside');
    map.id = 'lab-map';
    const detail = div('lab-inside');
    detail.id = 'lab-detail';
    const g = div('lab-inside');
    g.id = 'lab-gantt';
    const scheme = seg('lab-policy', Object.values(names), policies.indexOf(policy), (i) => {
      policy = policies[i];
      loadRows();
      Array.from($('lab-policy').children).forEach((b, j) =>
        b.setAttribute('aria-pressed', String(j === i)),
      );
      paint();
      inspect();
      bookmark();
    });
    const modeCtl = seg(
      'lab-mode',
      [reportText('等待'), reportText('工期'), reportText('改进')],
      mode,
      (i) => {
        mode = i;
        Array.from($('lab-mode').children).forEach((b, j) =>
          b.setAttribute('aria-pressed', String(j === i)),
        );
        paint();
        bookmark();
      },
    );
    const downloadOne = button(reportText('导出本组 JSON'), 'text', () =>
      save(
        pair.case +
          '-' +
          pair.seed +
          '-' +
          budget +
          'pct-' +
          (d.protocol ?? d.digest).slice(0, 8) +
          '.json',
        JSON.stringify({
          plan: d.digest,
          protocol_sha256: d.protocol ?? null,
          archive_sha256: d.archive_sha256 ?? null,
          primary_pct: d.primary_pct ?? null,
          budget_pct: budget,
          analysis_scope: d.primary_pct === budget ? 'primary' : 'exploratory',
          selected_policy: policy,
          committed_evaluations: Object.fromEntries(policies.map((k) => [k, point(k)?.cost ?? 0])),
          best_at_cap: Object.fromEntries(policies.map((k) => [k, at(pair[k], budget) ?? null])),
          selected_agent_id: focus,
          agents: d.agents,
          workers: d.workers,
          layers: d.layers,
          explore: d.explore,
          caseInfo,
          columns: d.columns,
          agentColumns: ['parents', 'work', 'tail', 'makespan', 'sequence'],
          pair,
        }),
        'application/json',
      ),
    );
    downloadOne.id = 'lab-json';
    const research = el('details', 'lab-fold');
    research.append(
      el('summary', '', reportText('测量口径与复跑方法')),
      note(
        reportText(
          '同一算例与种子下，两个策略共享依赖、搜索次数和随机流。长路径按从当前节点到末端的最大累计候选数派发。每次选择有 ',
        ) +
          d.explore +
          reportText(
            '% 概率均匀探索。两者均按整批提交，最终方案相同，比较重点是较早的质量和等待。',
          ),
      ),
      note(
        reportText(
          '图中每格是一名逻辑求解智能体。进程占用率按执行区间总长除以进程数与总耗时的乘积计算。小任务耗时受通信、同步和系统负载影响。未提交尝试 ',
        ) +
          d.incomplete +
          reportText(' 次。'),
      ),
      note(
        reportText(
          '原始数据含完整派发记录。离线页最多保留前 32,768 个配对节点的明细，汇总包含全部实验。下列命令在项目目录下新建档案。',
        ),
      ),
      el(
        'pre',
        '',
        'python -m swarmlab.lab run my-run --agents ' +
          d.agents +
          ' --workers ' +
          d.workers +
          ' --layers ' +
          d.layers +
          ' --cases ' +
          Object.keys(d.cases).join(' ') +
          ' --seeds ' +
          [...new Set(d.pairs.map((p) => p.seed))].join(' ') +
          ' --explore ' +
          d.explore +
          '\npython -m swarmlab.lab verify my-run --deep\npython -m swarmlab report --lab my-run -o my-run.html',
      ),
      note(reportText('计划 SHA-256 · ') + d.digest),
    );
    if (d.protocol)
      research.append(
        note(reportText('协议 SHA-256 · ') + d.protocol),
        note(reportText('证据包 SHA-256 · ') + d.archive_sha256),
      );
    if (d.study_id && !d.study_id.startsWith('demo')) {
      title.firstChild.append(
        el('span', 'tag purple', reportText('实验 ') + d.study_id.slice(0, 6)),
      );
    }
    host.replaceChildren(
      title,
      summary,
      filter,
      strategyPanel(),
      comparison,
      list,
      capacity(),
      div(
        'lab-flex between lab-section',
        heading(reportText('智能体协作与等待'), 'layers'),
        scheme,
      ),
      div(
        'layout',
        panel(reportText('派发热图'), 'grid', modeCtl, map),
        panel(reportText('单次派发'), 'scan', downloadOne, detail),
      ),
      panel(
        reportText('输出方案 · 机器甘特图'),
        'timeline',
        txt('JSPLIB · ' + pair.case.toUpperCase()),
        g,
      ),
      research,
    );
    drawBudget();
    paint();
    inspect();
    bookmark();
  }
  function open() {
    if (!host.childElementCount) render();
    else bookmark();
  }
  open.state = () => ({ di, pi, budget, mode, policy, focus, scope, comparing, weights });
  return open;
})();
