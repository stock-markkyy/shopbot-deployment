(() => {
  const sidebar = document.querySelector('[data-sidebar]');
  if (!sidebar) return;
  const words = text => text.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  function attachSearch(input) {
    const list = document.getElementById(input.getAttribute('aria-controls'));
    if (!list || input.dataset.bound) return;
    input.dataset.bound = 'true';
    const empty = list.querySelector('[data-directory-empty]');
    const count = input.parentElement.querySelector('[data-directory-count]');
    const groups = [...list.querySelectorAll('[data-directory-group]')].map(group => ({
      group,
      jump: group.id ? document.querySelector('.map-jumps a[href="#' + group.id + '"]') : null,
      items: [...group.querySelectorAll('[data-directory-item]')].map(item => ({
        item, text: words([group.querySelector('h2').textContent, item.textContent, item.dataset.tip || '', item.dataset.tasks || ''].join(' '))
      }))
    }));
    function filter() {
      const terms = words(input.value).split(' ').filter(Boolean);
      let matches = 0;
      for (const {group, jump, items} of groups) {
        const before = matches;
        for (const {item, text} of items) {
          item.hidden = !terms.every(term => text.includes(term));
          if (!item.hidden) matches++;
        }
        group.hidden = before === matches;
        if (jump) jump.hidden = group.hidden;
      }
      empty.hidden = matches > 0;
      if (count) count.textContent = matches === 1 ? '1 page' : matches + ' pages';
      if (sidebar.contains(list)) sidebar.scrollTop = 0;
    }
    input.closest('[data-filter-tools]').hidden = false;
    input.addEventListener('input',filter);
    input.addEventListener('keydown',event => {
      if (event.key === 'Escape' && input.value) {
        event.stopPropagation();
        event.preventDefault();
        input.value = '';
        filter();
      } else if (event.key === 'Enter') {
        event.preventDefault();
        const first = list.querySelector('[data-directory-item]:not([hidden])');
        if (first) (first.matches('a') ? first : first.querySelector('a')).focus();
      }
    });
    if (input.value) filter();
  }
  document.querySelectorAll('[data-directory-search]').forEach(attachSearch);
  const active = sidebar.querySelector('[aria-current=page]');
  if (active && active.offsetTop > sidebar.clientHeight - 60) {
    sidebar.scrollTop = active.offsetTop - sidebar.clientHeight / 2;
  }
})();

// A shortcut to a collapsed form should open it even on a repeat visit.
(() => {
  function reveal(hash) {
    if (!['#lookup', '#add-product'].includes(hash)) return;
    const panel = document.getElementById(hash.slice(1));
    if (panel?.matches('details.task-fold')) panel.open = true;
  }
  reveal(location.hash);
  window.addEventListener('hashchange', () => reveal(location.hash));
  document.addEventListener('click', e => {
    const href = e.target.closest('a')?.getAttribute('href');
    if (href) reveal(href);
  });
})();
