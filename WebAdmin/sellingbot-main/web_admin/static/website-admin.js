(() => {
  const preview = document.querySelector('[data-card-preview]');
  if (!preview) return;
  const field = name => document.querySelector('[name="' + name + '"]');
  const art = preview.querySelector('[data-art]');
  const label = preview.querySelector('[data-category-label]');
  const brand = field('card_brand');
  const colour = field('card_colour');
  const tint = field('custom_colour');
  const mode = field('use_art');
  const category = field('website_category');
  const subgroup = field('website_subgroup');
  const palette = {spotify:'#10854d',youtube:'#dc201c',nordvpn:'#2465ed',capcut:'#6744b9',
    lovable:'#c83674',netflix:'#d91f26',chatgpt:'#10a37f',canva:'#00a8cc',telegram:'#118ed7',surfshark:'#079693'};
  function asset(name, img) {
    const input = field(name), remove = field('remove_' + name);
    const saved = img.getAttribute('src');
    let url;
    input.addEventListener('change', () => {
      if (url) URL.revokeObjectURL(url);
      const file = input.files[0];
      url = null;
      if (file && file.size <= 5 * 1024 * 1024 && ['image/jpeg','image/png','image/webp'].includes(file.type)) {
        if (remove) remove.checked = false;
        url = URL.createObjectURL(file);
        if (name === 'logo') { brand.value = 'custom'; mode.checked = true; }
        else mode.checked = false;
      }
      draw();
    });
    remove?.addEventListener('change', () => {
      if (remove.checked) {
        input.value = '';
        if (url) URL.revokeObjectURL(url);
        url = null;
        if (name === 'logo' && brand.value === 'custom') brand.value = '';
      }
      draw();
    });
    return visible => {
      const src = remove?.checked ? null : url || saved;
      if (src) img.src = src;
      else img.removeAttribute('src');
      img.hidden = !src || !visible;
      return !img.hidden;
    };
  }
  const photo = asset('image', preview.querySelector('[data-preview-image]'));
  const logo = asset('logo', preview.querySelector('[data-custom-logo]'));
  function draw() {
    const title = field('website_name');
    if (title) preview.querySelector('strong').textContent = title.value.trim() || title.placeholder;
    label.textContent = [category.value.trim() || label.dataset.default, subgroup.value.trim()].filter(Boolean).join(' › ');
    const text = (preview.querySelector('strong').textContent + ' ' + label.textContent).toLowerCase();
    const auto = ['spotify','youtube','nord[ -]?vpn','capcut','lovable','netflix','chatgpt|gpt|openai','canva','telegram','surfshark']
      .findIndex(pattern => new RegExp(pattern).test(text));
    const key = brand.value || Object.keys(palette)[auto];
    art.hidden = photo(!mode.checked);
    art.style.setProperty('--glow', tint.checked ? colour.value : palette[key] || palette[Object.keys(palette)[auto]] || '#0e7c52');
    const custom = logo(key === 'custom');
    for (const icon of art.querySelectorAll('[data-icon]')) icon.hidden = icon.dataset.icon !== key;
    art.querySelector('[data-fallback]').hidden = custom || Boolean(palette[key]);
  }
  brand.addEventListener('change', () => {
    mode.checked = true;
    if (brand.value !== 'custom') {field('logo').value = ''; field('logo').dispatchEvent(new Event('change'));}
    draw();
  });
  colour.addEventListener('input', () => { tint.checked = true; mode.checked = true; draw(); });
  for (const input of [category, subgroup, tint, mode, field('website_name')]) input.addEventListener('input', draw);
  draw();
})();

(() => {
  const editor = document.querySelector('[data-search-editor]');
  if (!editor) return;
  const form = editor.closest('form');
  const defaults = JSON.parse(editor.dataset.suggestions);
  const value = name => form.elements.namedItem(name).value.trim() || defaults[name] || '';
  const copySection = document.querySelector('#public-copy');
  // Only persist edits. Saving artwork or toggling visibility must keep future defaults live.
  function automatic(inputs, values, anchor, group = false) {
    const controls = document.createElement('small');
    controls.className = 'muted';
    const status = document.createElement('span');
    const reset = document.createElement('button');
    reset.type = 'button';
    reset.className = 'website-action';
    reset.textContent = group ? 'Restore automatic FAQs' : 'Use automatic';
    controls.append(status, ' ', reset);
    anchor.after(controls);
    const same = () => inputs.every((input, i) => input.value.trim() === values[i].trim());
    const empty = () => inputs.every(input => !input.value.trim());
    // Preserve existing explicit overrides even when they match today's automatic text.
    let manual = !empty();
    function update() {
      reset.hidden = !manual;
      status.textContent = manual ? 'Edited' : 'Automatic';
      if (group) inputs.forEach((input, i) => {
        if (i % 2) return;
        input.closest('details').querySelector('summary').textContent =
          'Question ' + (i / 2 + 1) + ' · ' + (input.value.trim() || 'Add FAQ');
      });
    }
    function restore() {
      inputs.forEach((input,i) => { input.value = values[i]; });
      manual = false;
      update();
    }
    if (!manual) restore();
    else update();
    reset.addEventListener('click', () => { restore(); refresh(); });
    for (const input of inputs) input.addEventListener('input', () => {
      manual = !empty() && !same();
      update();
    });
    inputs[0].form.addEventListener('formdata', event => {
      if (!manual && (same() || empty())) {
        for (const input of inputs) event.formData.set(input.name, '');
      }
    });
  }
  for (const [name, text] of Object.entries(defaults)) {
    if (name === 'faq' || !text) continue;
    const input = form.elements.namedItem(name);
    automatic([input], [text], input.closest('label'));
  }
  const faq = [...copySection.querySelectorAll('details input, details textarea')];
  if (faq.length && defaults.faq) {
    const pairs = defaults.faq.flat();
    automatic(faq, faq.map((_, i) => pairs[i] || ''), copySection.querySelector('[data-faq-hint]'), true);
  }
  function refresh() {
    const title = value('seo_title') || editor.dataset.name;
    const summary = form.elements.faq_locked ? 'Protected safety notice' : value('seo_description');
    const slug = value('seo_slug') || editor.dataset.defaultSlug;
    editor.querySelector('[data-search-url]').textContent =
      'stockmarkky.com/products/' + slug + '-' + editor.dataset.key;
    editor.querySelector('[data-search-title]').textContent = title + ' · Stock Markky';
    editor.querySelector('[data-search-description]').textContent =
      summary || 'Automatic description from product details';
    const hints = [summary.length + '/160 description characters'];
    if (!form.elements.visible.checked) hints.push('Not published');
    if (form.elements.seo_hidden.checked) hints.push('Excluded from search');
    if (!value('plan_details')) hints.push('Check activation instructions');
    if (!value('image_alt')) hints.push('Check image description');
    editor.querySelector('[data-search-checks]').textContent = hints.join(' · ');
  }
  form.addEventListener('input', refresh);
  refresh();
})();

document.querySelectorAll('[data-safety-choice]').forEach(select => {
  const preview = document.getElementById(select.name);
  const refresh = () => { preview.textContent = select.selectedOptions[0].textContent; };
  select.addEventListener('change', refresh);
  refresh();
});
