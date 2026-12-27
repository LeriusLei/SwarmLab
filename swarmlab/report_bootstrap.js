const reportText = (text) =>
  swarmPreferences.english ? (Object.hasOwn(reportLabels, text) ? reportLabels[text] : text) : text;

function translateReportShell() {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = node.nodeValue.trim();
    if (node.parentElement.tagName !== 'SCRIPT' && Object.hasOwn(reportLabels, text)) {
      node.nodeValue = node.nodeValue.replace(text, reportText(text));
    }
  }
  for (const el of document.querySelectorAll('[title], [aria-label], [placeholder]')) {
    for (const attr of ['title', 'aria-label', 'placeholder']) {
      if (el.hasAttribute(attr)) el.setAttribute(attr, reportText(el.getAttribute(attr)));
    }
  }
  document.title = reportText('Swarmlab · 多智能体运行分析');
}

const reportShell = [...document.body.children]
  .filter((element) => element.tagName !== 'SCRIPT')
  .map((element) => element.cloneNode(true));
let reportState;
let reportListeners;

function startReport() {
  if (reportListeners) {
    const state = reportState();
    const scrollY = window.scrollY;
    const details = Array.from(document.querySelectorAll('details'), (d) => d.open);
    reportListeners.abort();
    document.body.replaceChildren(...reportShell.map((element) => element.cloneNode(true)));
    mountReportWithState(state);
    document.querySelectorAll('details').forEach((d, i) => {
      if (details[i]) d.open = true;
    });
    window.scrollTo(0, scrollY);
    document.getElementById('report-lang').focus({ preventScroll: true });
  } else {
    mountReportWithState({});
  }
}

function mountReportWithState(state) {
  swarmPreferences.apply();
  translateReportShell();
  reportListeners = new AbortController();
  reportState = mountReport(state, reportListeners.signal);
}

startReport();
