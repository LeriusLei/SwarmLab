const swarmPreferences = (() => {
  const languageKey = 'swarmlab-language';
  const themeKey = 'swarmlab-theme';
  const params = new URLSearchParams(location.search);
  function stored(key) {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  }
  function save(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch {}
  }
  const valid = (value, allowed) => (allowed.includes(value) ? value : null);
  let language =
    valid(params.get('lang'), ['en', 'zh']) ??
    valid(stored(languageKey) ?? stored('marow-language'), ['en', 'zh']) ??
    'zh';
  let theme =
    valid(params.get('theme'), ['light', 'dark']) ??
    (stored(themeKey) === 'dark' ? 'dark' : 'light');

  function apply() {
    document.documentElement.lang = language === 'en' ? 'en' : 'zh-CN';
    document.documentElement.classList.toggle('dark', theme === 'dark');
    for (const link of document.querySelectorAll('a[data-swarm-page]')) {
      const url = new URL(link.getAttribute('href'), location.href);
      url.searchParams.set('lang', language);
      url.searchParams.set('theme', theme);
      link.href = url.href;
    }
  }
  function updateURL() {
    const url = new URL(location.href);
    url.searchParams.set('lang', language);
    url.searchParams.set('theme', theme);
    // Some browsers limit history changes for file URLs. Links carry preferences independently.
    try {
      history.replaceState(history.state, '', url);
    } catch {}
    apply();
  }
  // Only pass enumerated view settings and numeric selections via the fragment.
  // Drafts, free-text searches and evidence are never serialized into links.
  function route() {
    const [name, query] = location.hash.slice(1).split('?', 2);
    const args = new URLSearchParams(query);
    const integer = (key, min, max, fallback) => {
      const value = args.get(key);
      if (!/^\d{1,10}$/.test(value)) return fallback;
      const n = Number(value);
      return n >= min && n <= max ? n : fallback;
    };
    return { name, args, integer };
  }
  function fragment(name, options = {}) {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(options)) if (value != null) params.set(key, value);
    return '#' + name + (params.size ? '?' + params : '');
  }
  function remember(name, options, push = false) {
    const hash = fragment(name, options);
    if (location.hash === hash) return;
    try {
      if (push) history.pushState(null, '', hash);
      else history.replaceState(history.state, '', hash);
    } catch {}
  }
  return {
    updateURL,
    route,
    remember,
    fragment,
    get english() {
      return language === 'en';
    },
    toggleLanguage() {
      language = language === 'en' ? 'zh' : 'en';
      save(languageKey, language);
      updateURL();
    },
    toggleTheme() {
      theme = theme === 'dark' ? 'light' : 'dark';
      save(themeKey, theme);
      updateURL();
    },
    apply,
    themeButton(button) {
      const labels =
        language === 'en'
          ? ['Switch to dark mode', 'Switch to light mode']
          : ['切换深色模式', '切换浅色模式'];
      button.textContent = theme === 'dark' ? '☀' : '☾';
      button.title = labels[theme === 'dark' ? 1 : 0];
      button.setAttribute('aria-label', button.title);
    },
  };
})();
