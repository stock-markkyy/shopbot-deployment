(() => {
  const key = 'stock-markkyy-storefront-theme';
  const root = document.documentElement;
  const system = window.matchMedia('(prefers-color-scheme: dark)');
  const meta = document.querySelector('meta[name="theme-color"]');
  let toggle;

  function savedTheme() {
    try {
      const value = localStorage.getItem(key);
      return value === 'light' || value === 'dark' ? value : null;
    } catch {
      return null;
    }
  }

  let preference = savedTheme();

  function applyTheme() {
    const theme = preference ?? (system.matches ? 'dark' : 'light');
    const dark = theme === 'dark';
    root.dataset.theme = theme;
    meta?.setAttribute('content', dark ? '#0e1728' : '#ffffff');
    if (toggle) {
      toggle.setAttribute('aria-pressed', String(dark));
      toggle.title = dark ? 'Switch to light mode' : 'Switch to dark mode';
    }
  }

  applyTheme();

  document.addEventListener('DOMContentLoaded', () => {
    toggle = document.querySelector('[data-theme-toggle]');
    if (!toggle) return;
    applyTheme();
    toggle.hidden = false;
    toggle.addEventListener('click', () => {
      preference = root.dataset.theme === 'dark' ? 'light' : 'dark';
      applyTheme();
      try {
        localStorage.setItem(key, preference);
      } catch {
        // The toggle still works on this page if storage is disabled.
      }
    });
  });

  system.addEventListener('change', () => {
    if (!preference) applyTheme();
  });

  window.addEventListener('storage', (event) => {
    if (event.key === key || event.key === null) {
      preference = savedTheme();
      applyTheme();
    }
  });
})();
