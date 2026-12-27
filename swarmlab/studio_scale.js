let scaleSize = db.scale.plan.design.sizes.at(-1);
let scaleDeadline = db.scale.plan.design.deadlines_ms.at(-1);

function median(values) {
  const numbers = values.filter((x) => x != null).sort((a, b) => a - b);
  if (!numbers.length) return null;
  const mid = Math.floor(numbers.length / 2);
  return numbers.length % 2 ? numbers[mid] : (numbers[mid - 1] + numbers[mid]) / 2;
}

function renderScale() {
  const { rows, plan, sha } = db.scale;
  const design = plan.design;
  const variants = [
    ['hub', t('集中 · 单审核位', 'Central · serial review'), 'hub'],
    ['pool', t('集中 · 审核池', 'Central · pooled review'), 'pool'],
    ['exact', t('分组 · 精确筛选', 'Grouped · exact filter'), 'exact'],
    ['proxy', t('分组 · 近似筛选', 'Grouped · proxy filter'), 'proxy'],
  ];
  const current = rows.filter((x) => x.agents === scaleSize);
  const summaries = variants.map(([arm, name, style]) => {
    const sample = current.filter((x) => x.topology === arm);
    const cutoff = sample.map((row) => row.deadlines.find((x) => x.deadline_ms === scaleDeadline));
    return {
      arm,
      name,
      style,
      finish: median(sample.map((x) => x.finish_ms)),
      queue: median(sample.map((x) => x.root_p95_wait_ms)),
      work: median(sample.map((x) => x.review_work_ms)),
      root: median(sample.map((x) => x.root_bytes)),
      bytes: median(sample.map((x) => x.bytes)),
      regret: median(sample.map((x) => x.final_regret)),
      represented: median(cutoff.map((x) => x.represented)),
      count: cutoff.filter((x) => x.regret != null).length,
      quality: median(cutoff.map((x) => x.regret)),
    };
  });
  const select = (id, label, options, value, suffix = '') =>
    `<label class="filter">${label}<select id="${id}">${options.map((x) => `<option value="${x}" ${value === x ? 'selected' : ''}>${num(x)}${suffix}</option>`).join('')}</select></label>`;
  const cells = (xs) => xs.map((x) => `<td>${x}</td>`).join('');
  const rowNames = Object.fromEntries(variants.map((v) => [v[0], v[1]]));
  root.innerHTML =
    head(
      t('离散事件仿真', 'DISCRETE-EVENT SIMULATION'),
      t('协作如何随规模变化？', 'How does coordination scale?'),
      `<a class="action" href="datasets/scale-study.zip" download>${t('下载原始事件与结果', 'Download events and outcomes')} ↓</a>`,
    ) +
    `<p class="sub">${t(
      `同一批模拟提案 · ${design.proposal_slots} 个提案并发位 · ${design.review_slots} 个审核位（单审核位用作瓶颈对照）· ${design.seeds.length} 个配对种子`,
      `Shared simulated proposals · ${design.proposal_slots} proposal slots · ${design.review_slots} review slots (serial review exposes the bottleneck) · ${design.seeds.length} paired seeds`,
    )}</p>
    <section class="scale-top">
      <div class="row"><div class="actions">
        ${select('scale-size', t('提案智能体', 'Proposal agents'), design.sizes, scaleSize)}
        ${select('scale-deadline', t('模拟截止时间', 'Simulated deadline'), design.deadlines_ms, scaleDeadline, ' ms')}
      </div><div class="hint">${t('同种子复用候选质量、时长、消息大小', 'Paired seeds share quality, service times, and payload sizes')}</div></div>
      <div class="grid scale-grid">
        <div><h2>${t('根节点完成审核 · 中位数', 'Root review completion · median')}</h2>
          ${summaries
            .map(
              (
                x,
              ) => `<div class="scale-line"><div class="row"><span>${x.name}</span><strong>${num(x.finish)} ms</strong></div>
          <div class="scale-track"><span class="${x.style}" style="width:${(100 * x.finish) / Math.max(...summaries.map((s) => s.finish))}%"></span></div></div>`,
            )
            .join('')}
        </div>
        <div><h2>${t('到截止时间时覆盖的提案', 'Proposals represented by deadline')}</h2>
          ${summaries
            .map(
              (
                x,
              ) => `<div class="scale-line"><div class="row"><span>${x.name}</span><strong>${num(x.represented)} / ${num(scaleSize)}</strong></div>
          <div class="scale-track"><span class="${x.style}" style="width:${(100 * x.represented) / scaleSize}%"></span></div></div>`,
            )
            .join('')}
        </div>
      </div>
      <p>${t('分组必须先收齐本组提案，再把一个获胜项交给根节点。根节点可在所有组到齐前给出当前最优。', 'Each group waits for its members, then forwards one winner. The root can emit an incumbent before every group arrives.')}</p>
    </section>
    <section class="note">
      <div class="row"><h2>${t('通信成本与决策质量', 'Communication and decision quality')}</h2><button id="scale-csv">CSV ↓</button></div>
      <div class="scroll"><table><thead><tr>${[
        t('结构', 'Topology'),
        t('根排队 P95 · ms', 'Root wait P95 · ms'),
        t('根接收 · KiB', 'Root traffic · KiB'),
        t('全网 · KiB', 'Total traffic · KiB'),
        t('审核工时 · ms', 'Review work · ms'),
        t('截止前有结果', 'Decision by deadline'),
        t('截止遗憾', 'Deadline regret'),
        t('最终遗憾', 'Final regret'),
      ]
        .map((x) => `<th>${x}</th>`)
        .join('')}</tr></thead>
      <tbody>${summaries
        .map(
          (x) =>
            `<tr>${cells([
              x.name,
              num(x.queue),
              num(x.root / 1024),
              num(x.bytes / 1024),
              num(x.work),
              x.count + ' / ' + design.seeds.length,
              num(x.quality),
              num(x.regret),
            ])}</tr>`,
        )
        .join('')}</tbody></table></div>
      <p>${t('表中为种子间中位数。遗憾是选中提案的真实成本减去该种子的全体候选最小成本。截止前无结果保留为空，并单报分母。', 'Values are medians across seeds. Regret is the selected true cost minus the lowest cost among all proposals for that seed. Runs with no decision by the deadline remain missing and are counted separately.')}</p>
      <details><summary>${t('查看逐种子结果与协议摘要', 'Per-seed outcomes and protocol digest')}</summary>
        <div class="scroll"><table><thead><tr>${[t('种子', 'Seed'), t('结构', 'Topology'), t('完工 ms', 'Completion ms'), t('截止覆盖', 'Deadline coverage'), t('截止遗憾', 'Deadline regret'), t('最终遗憾', 'Final regret')].map((x) => `<th>${x}</th>`).join('')}</tr></thead>
        <tbody>${current
          .map((r) => {
            const d = r.deadlines.find((x) => x.deadline_ms === scaleDeadline);
            return `<tr>${cells([r.seed, rowNames[r.topology], r.finish_ms, d.represented, num(d.regret), r.final_regret])}</tr>`;
          })
          .join('')}</tbody></table></div>
        <p><code>${sha}</code></p>
      </details>
    </section>
    <section class="note"><h2>${t('实验条件', 'Experimental conditions')}</h2>
      <p>${t(
        `每组 ${design.group_size} 个提案。精确筛选按真实成本选最小值，近似筛选先加噪声再排名，根节点按真实成本验收。模拟的工时、传输和评分误差来自设定分布。复跑可调整规模、种子、审核位、组大小和截止时间。`,
        `Each group has up to ${design.group_size} proposals. Exact filtering ranks true cost, proxy filtering ranks noisy cost, and the root evaluates the true cost. Service times, transfer delays, and scoring errors use configured simulation assumptions. The CLI varies scale, seeds, slots, group size and deadlines.`,
      )}</p><p><code>python -B -m swarmlab.scale --help</code></p>
    </section>`;
  $('#scale-size').onchange = (e) => {
    scaleSize = Number(e.target.value);
    show();
    $('#scale-size').focus({ preventScroll: true });
  };
  $('#scale-deadline').onchange = (e) => {
    scaleDeadline = Number(e.target.value);
    show();
    $('#scale-deadline').focus({ preventScroll: true });
  };
  $('#scale-csv').onclick = () =>
    csv(
      'Swarmlab-scaling-' + scaleSize + '-' + scaleDeadline + 'ms',
      [
        'protocol',
        'agents',
        'seed',
        'topology',
        'finish_ms',
        'root_p95_wait_ms',
        'root_bytes',
        'messages',
        'bytes',
        'review_work_ms',
        'final_regret',
        'deadline_ms',
        'represented',
        'deadline_regret',
      ],
      current.map((r) => {
        const d = r.deadlines.find((x) => x.deadline_ms === scaleDeadline);
        return [
          sha,
          r.agents,
          r.seed,
          r.topology,
          r.finish_ms,
          r.root_p95_wait_ms,
          r.root_bytes,
          r.messages,
          r.bytes,
          r.review_work_ms,
          r.final_regret,
          d.deadline_ms,
          d.represented,
          d.regret,
        ];
      }),
    );
}

window.addEventListener('popstate', () => {
  swarmPreferences.updateURL();
  restoreStudio();
  if (online && tab === 'study') refresh().catch(failed);
});
restoreStudio();
if (online) refresh().catch(failed);
