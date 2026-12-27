const scheduleReasons = {
  run_not_closed_successfully: reportText('需要起止时间可比较且成功闭合的运行。'),
  trace_incomplete: reportText('所需事件流未声明完整，或有采样、序号缺口。'),
  dependency_capture_incomplete: reportText('需要完整的声明依赖。'),
  task_lifecycle_incomplete: reportText('逻辑任务、尝试或终态无法闭合。'),
  task_service_incomplete: reportText('存在缺失或超出尝试边界的活动区间。'),
  task_time_inconsistent: reportText('任务时间与尝试或运行边界不一致。'),
  dependency_unsupported: reportText('存在未支持的依赖类型、滞后或不可用端点。'),
  dependency_cycle: reportText('已声明的依赖中存在环。'),
  observed_dependency_violation: reportText('已记录的开始时间与声明依赖冲突。'),
};
const queueOutcome = {
  'resource.acquired': reportText('获得资源'),
  'resource.cancelled': reportText('已取消'),
  'resource.rejected': reportText('被拒绝'),
  'task.resumed': reportText('恢复'),
};

function scheduleMetric(label, value, note, key, tone) {
  const node = el('div', 'metric');
  const header = el('div', 'metriclabel');
  header.append(symbol(key, tone), label);
  node.append(header, el('div', 'num', value), el('small', '', note));
  return node;
}

function scheduleCoverage(box, title, detail, state) {
  const entry = el('div', 'schedule-coverage');
  const texts = el('div');
  texts.append(el('b', '', title), el('small', '', detail));
  entry.append(
    texts,
    el(
      'span',
      'tag ' +
        (state === reportText('齐备') ? 'good' : state === reportText('部分') ? 'gold' : 'purple'),
      state,
    ),
  );
  box.append(entry);
}

function scheduleChart(box, cp) {
  const route = el('div', 'schedule-route');
  cp.path.forEach((task, index) => {
    if (index) route.append(el('span', '', '→'));
    route.append(el('b', '', task));
  });
  const header = el('div', 'schedule-path-summary');
  header.append(route, el('span', 'tag purple', fmt(cp.lower_bound_ms)));
  box.append(
    header,
    el(
      'p',
      'schedule-note',
      reportText('以每个任务的活动区间并集为固定时长。条带表示依赖约束下最早可开始的时刻。'),
    ),
  );
  const caption = el('div', 'schedule-lane schedule-caption');
  const axis = el('span', 'schedule-axis');
  axis.append(
    el('span', '', fmt(0)),
    el('span', '', fmt(cp.lower_bound_ms / 2)),
    el('span', '', fmt(cp.lower_bound_ms)),
  );
  caption.append(el('span', '', reportText('任务')), axis, el('span', '', reportText('总时差')));
  box.append(caption);
  for (const item of cp.tasks) {
    const lane = button('', 'schedule-lane schedule-task', () =>
      show(
        reportText('任务 ') + item.task + reportText(' · 关键路径证据'),
        [...cp.evidence, ...item.evidence],
        reportText('活动 ') +
          fmt(item.service_ms) +
          reportText(' · 最早开始 ') +
          fmt(item.earliest_ms) +
          reportText(' · 总时差 ') +
          fmt(item.slack_ms),
      ),
    );
    const track = el('div', 'schedule-track');
    const bar = el('span', 'schedule-bar' + (item.slack_ms === 0 ? ' critical' : ''));
    bar.style.left = (100 * item.earliest_ms) / cp.lower_bound_ms + '%';
    bar.style.width = (100 * item.service_ms) / cp.lower_bound_ms + '%';
    track.append(bar);
    lane.append(
      el('span', 'schedule-task-label', item.task),
      track,
      el('span', '', fmt(item.slack_ms)),
    );
    lane.title =
      item.task +
      reportText(' · 活动 ') +
      fmt(item.service_ms) +
      reportText(' · 总时差 ') +
      fmt(item.slack_ms);
    box.append(lane);
  }
}

function scheduleWaits(box, diagnostics) {
  const { waits, queues, pools } = diagnostics;
  if (!waits.length && !pools.length) {
    box.append(el('p', 'schedule-note', reportText('本次记录没有可配对的等待或资源租约。')));
    return;
  }
  const totals = el('div', 'tags');
  for (const item of waits) {
    const label = labels[item.kind] || item.kind;
    totals.append(
      button(label + ' ' + fmt(item.ms), '', () =>
        show(label, item.evidence, reportText('同类区间取并集。不同等待原因可重叠。')),
      ),
    );
  }
  if (waits.length) box.append(totals);
  for (const queue of queues) {
    const title = reportText('任务 ') + queue.task + reportText(' · 排队 ') + fmt(queue.waiting_ms);
    const haveCapacity = queue.capacity_blocked_ms != null;
    const reason = haveCapacity
      ? reportText('按可见占用计算的容量不足 ') + fmt(queue.capacity_blocked_ms)
      : reportText('请求或容量证据不足');
    const detail = reportText('其他任务有活动 ') + fmt(queue.parallel_activity_ms) + ' · ' + reason;
    box.append(
      row('wait', 'gold', title, detail, () =>
        show(
          title,
          queue.evidence,
          [
            queue.resource,
            queueOutcome[queue.terminal],
            detail,
            reportText('资源池可能存在未观测的使用者或准入条件。'),
          ]
            .filter(Boolean)
            .join(' · '),
        ),
      ),
    );
  }
  for (const pool of pools) {
    const observed = pool.leases.flatMap((x) => x.evidence);
    const cap = pool.capacity;
    const title = pool.resource + reportText(' · 已观测占用');
    const resourceWindow = cap
      ? reportText('容量 ') +
        cap.quantity +
        ' ' +
        pool.unit +
        reportText(' · 有效期 ') +
        fmt(cap.start) +
        '–' +
        fmt(cap.end)
      : reportText('容量日历无法对齐');
    const desc =
      pool.known + ' / ' + pool.requests + reportText(' 个记录到的租约成对 · ') + resourceWindow;
    if (observed.length || cap) {
      const total = +(pool.occupancy_ms / 1000).toFixed(6) + ' ' + pool.unit + '·s';
      box.append(
        row(
          'layers',
          'blue',
          title,
          desc,
          () =>
            show(title, [...observed, ...(cap?.evidence || [])], total + ' · ' + resourceWindow),
          el('b', '', total),
        ),
      );
    } else box.append(el('p', 'schedule-note', title + ' · ' + desc));
  }
}

function renderSchedule() {
  const stats = $('schedule-stats');
  const path = $('schedule-path');
  const coverage = $('schedule-coverage');
  const waits = $('schedule-waits');
  const ready = $('schedule-ready');
  for (const box of [stats, path, coverage, waits, ready]) box.replaceChildren();
  const publicRun = r.source === 'mast';
  $('schedule').classList.toggle('schedule-public', publicRun);
  $('schedule-path-panel').hidden = publicRun;
  $('schedule-wait-panel').hidden = publicRun;
  if (publicRun) {
    stats.append(
      scheduleMetric(
        reportText('数据来源'),
        r.framework,
        reportText('MAST-Data 公开研究轨迹'),
        'tree',
        'purple',
      ),
      scheduleMetric(
        reportText('可查看记录'),
        r.events.length,
        reportText(r.benchmark),
        'list',
        'blue',
      ),
    );
    scheduleCoverage(
      coverage,
      reportText('角色参与与输出顺序'),
      reportText('已提取的消息或日志记录可以回查。'),
      reportText('部分'),
    );
    scheduleCoverage(
      coverage,
      reportText('任务依赖与生命周期'),
      reportText('缺少完整的任务图、就绪、派发和活动区间。'),
      reportText('缺失'),
    );
    scheduleCoverage(
      coverage,
      reportText('资源容量与排队'),
      reportText('缺少可配对的请求、授权、释放和资源池日历。'),
      reportText('缺失'),
    );
    scheduleCoverage(
      coverage,
      reportText('策略效果比较'),
      reportText('需要同批任务的策略分配、统一验收和完整成本。'),
      reportText('待采集'),
    );
    return;
  }

  const diag = r.schedule;
  const cp = diag.critical_path;
  const decisions = diag.decisions;
  stats.append(
    scheduleMetric(
      reportText('运行耗时'),
      fmt(r.wall_ms),
      reportText('日志记录的起止时间'),
      'clock',
      'blue',
    ),
    scheduleMetric(
      reportText('依赖下界'),
      fmt(cp.lower_bound_ms),
      reportText('资源不限 · 工作量固定'),
      'tree',
      'purple',
    ),
    scheduleMetric(
      reportText('已观测等待'),
      fmt(r.waiting_ms),
      reportText('所有已配对等待取并集'),
      'wait',
      'gold',
    ),
    scheduleMetric(
      reportText('运行级验收'),
      verdict[r.quality] || r.quality,
      reportText('同一验收口径才能比较策略'),
      'shield',
      r.quality === 'pass' ? 'good' : r.quality === 'fail' ? 'bad' : 'gold',
    ),
  );
  if (cp.reason) path.append(el('p', 'schedule-note', scheduleReasons[cp.reason]));
  else scheduleChart(path, cp);

  scheduleCoverage(
    coverage,
    reportText('依赖与工作量'),
    cp.reason ? scheduleReasons[cp.reason] : reportText('完整声明依赖与配对活动已通过预检。'),
    cp.reason ? reportText('缺失') : reportText('齐备'),
  );
  scheduleCoverage(
    coverage,
    reportText('就绪与首次开始'),
    diag.ready.length + ' / ' + diag.ready_total + reportText(' 个已开始任务可对齐。'),
    diag.ready_total && diag.ready.length === diag.ready_total
      ? reportText('齐备')
      : diag.ready.length
        ? reportText('部分')
        : reportText('缺失'),
  );
  const capacityCount = diag.pools.filter((p) => p.capacity != null).length;
  scheduleCoverage(
    coverage,
    reportText('资源池日历与占用'),
    capacityCount + reportText(' 个池有可对齐的容量。统计限于可见租约。'),
    diag.pools.length ? reportText('部分') : reportText('缺失'),
  );
  scheduleCoverage(
    coverage,
    reportText('决策与动作覆盖'),
    decisions.complete +
      ' / ' +
      decisions.total +
      reportText(' 条候选集完整，') +
      decisions.positive_support +
      reportText(' 条对所有可行动作记录了正概率。'),
    decisions.total ? reportText('部分') : reportText('缺失'),
  );
  scheduleCoverage(
    coverage,
    reportText('策略效果比较'),
    reportText('当前是单次运行诊断。需要对照组、独立任务和一致的验收。'),
    reportText('待采集'),
  );

  scheduleWaits(waits, diag);
  for (const e of [...diag.ready].sort((a, b) => b.delay_ms - a.delay_ms)) {
    const title = reportText('任务 ') + e.task;
    ready.append(
      row(
        'clock',
        'blue',
        title,
        reportText('就绪 → 首次开始'),
        () => show(title, e.evidence, reportText('已记录的间隔 ') + fmt(e.delay_ms)),
        el('b', '', fmt(e.delay_ms)),
      ),
    );
  }
  if (!diag.ready.length)
    ready.append(el('p', 'schedule-note', reportText('暂无可配对的就绪和首次开始记录。')));
}
