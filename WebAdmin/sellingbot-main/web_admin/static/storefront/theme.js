(() => {
  const key = 'stock-markkyy-storefront-theme';
  const root = document.documentElement;
  const system = window.matchMedia('(prefers-color-scheme: dark)');
  const meta = document.querySelector('meta[name="theme-color"]');
  let toggle;
  let options = [];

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
    for (const option of options) {
      option.checked = option.value === (preference ?? 'system');
    }
  }

  applyTheme();

  function setPreference(value) {
    preference = value;
    applyTheme();
    try {
      if (preference) localStorage.setItem(key, preference);
      else localStorage.removeItem(key);
    } catch {
      // The selected theme still works on this page if storage is disabled.
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    toggle = document.querySelector('[data-theme-toggle]');
    if (toggle) {
      toggle.hidden = false;
      toggle.addEventListener('click', () => {
        setPreference(root.dataset.theme === 'dark' ? 'light' : 'dark');
      });
    }

    const themeControls = document.querySelector('[data-theme-controls]');
    if (themeControls) {
      options = themeControls.querySelectorAll('[data-theme-preference]');
      themeControls.hidden = false;
      themeControls.addEventListener('change', (event) => {
        const value = event.target.value;
        setPreference(value === 'light' || value === 'dark' ? value : null);
      });
    }
    applyTheme();

    const menu = document.querySelector('[data-account-menu]');
    if (!menu) return;
    menu.addEventListener('click', (event) => {
      if (event.target.closest('a')) menu.open = false;
    });
    document.addEventListener('click', (event) => {
      if (!menu.contains(event.target)) menu.open = false;
    });
    menu.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && menu.open) {
        menu.open = false;
        menu.querySelector('summary').focus();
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
