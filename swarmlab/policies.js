// Fixed per-node solutions are valid only for the verified job-shop archives.
// The ready heap knows the graph and evaluation counts, never the solution scores.
function replaySchedule(nodes, width, cap, weights) {
  const children = nodes.map(() => []),
    pending = nodes.map(([ps], id) => {
      for (const p of ps) children[p].push(id);
      return ps.length;
    });
  const features = nodes.map(([, work, tail], id) => [tail, -work, children[id].length]);
  const norm = weights.map((_, j) => features.reduce((a, f) => Math.max(a, Math.abs(f[j])), 1));
  const priorities = features.map((f) => weights.reduce((s, w, j) => s + (w * f[j]) / norm[j], 0));
  const heap = [],
    release = [];
  let wave = 0,
    used = 0,
    best = null,
    count = 0;
  function before(a, b) {
    return (priorities[b] - priorities[a] || release[a] - release[b] || a - b) < 0;
  }
  function push(id) {
    release[id] = wave;
    let i = heap.length;
    while (i && before(id, heap[(i - 1) >> 1])) {
      heap[i] = heap[(i - 1) >> 1];
      i = (i - 1) >> 1;
    }
    heap[i] = id;
  }
  function pop() {
    const result = heap[0],
      last = heap.pop();
    if (heap.length) {
      let i = 0;
      while (2 * i + 1 < heap.length) {
        let k = 2 * i + 1;
        if (k + 1 < heap.length && before(heap[k + 1], heap[k])) k++;
        if (!before(heap[k], last)) break;
        heap[i] = heap[k];
        i = k;
      }
      heap[i] = last;
    }
    return result;
  }
  pending.forEach((n, i) => {
    if (!n) push(i);
  });
  const curve = [];
  while (heap.length) {
    const batch = Array.from({ length: Math.min(width, heap.length) }, pop);
    const work = batch.reduce((s, i) => s + nodes[i][1], 0);
    if (used + work > cap) break;
    wave++;
    used += work;
    count += batch.length;
    for (const i of batch) {
      best = Math.min(best ?? Infinity, nodes[i][3]);
      for (const c of children[i]) if (!--pending[c]) push(c);
    }
    curve.push([used, best]);
  }
  return { used, best, count, curve };
}

// Independent unit is a seed block, with equal weight for each fixed benchmark.
// Two-sided exact sign test on non-ties and a central order-statistic interval.
function seedEvidence(data, at) {
  const cases = Object.keys(data.cases),
    blocks = new Map();
  for (const p of data.pairs) {
    if (!blocks.has(p.seed)) blocks.set(p.seed, new Map());
    const a = at(p.fifo),
      b = at(p.tail);
    if (a != null && b != null)
      blocks.get(p.seed).set(p.case, (100 * (b - a)) / data.cases[p.case].optimum);
  }
  const rows = Array.from(blocks, ([seed, m]) => [
    seed,
    m.size === cases.length ? cases.reduce((s, c) => s + m.get(c), 0) / cases.length : null,
  ]);
  const x = rows
    .map((r) => r[1])
    .filter((v) => v !== null)
    .sort((a, b) => a - b);
  const n = x.length,
    neg = x.filter((v) => v < 0).length,
    pos = x.filter((v) => v > 0).length;
  function tails(k) {
    const values = [];
    let prob = 2 ** -k,
      sum = 0;
    for (let j = 0; j <= Math.floor(k / 2); j++) {
      sum += prob;
      values.push(Math.min(1, sum * 2));
      prob *= (k - j) / (j + 1);
    }
    return values;
  }
  const i = tails(n).findLastIndex((p) => p <= 0.05);
  return {
    rows,
    n,
    neg,
    pos,
    median: n ? (x[(n - 1) >> 1] + x[n >> 1]) / 2 : null,
    ci: i < 0 ? null : [x[i], x[n - i - 1]],
    p: neg + pos ? tails(neg + pos)[Math.min(neg, pos)] : null,
  };
}
