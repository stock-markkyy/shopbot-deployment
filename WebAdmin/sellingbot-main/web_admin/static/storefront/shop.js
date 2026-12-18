const feedback = document.querySelector('#shop-feedback');

async function copy(button, text) {
  if (!text) return;
  const label = button.textContent;
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = 'Copied';
    feedback.textContent = 'Copied to clipboard.';
  } catch {
    const range = document.createRange();
    const value = button.parentElement.querySelector('code, pre, strong');
    if (value) {
      range.selectNodeContents(value);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }
    feedback.textContent = 'Select and copy the value manually.';
    button.textContent = 'Copy manually';
  }
  window.setTimeout(() => {
    if (button.isConnected) button.textContent = label;
  }, 2200);
}

document.addEventListener('click', (event) => {
  const copyButton = event.target.closest('[data-copy-value], [data-copy-item]');
  if (copyButton) {
    const value = copyButton.dataset.copyValue ?? copyButton.parentElement.querySelector('pre')?.textContent;
    void copy(copyButton, value);
  }
  const amount = event.target.closest('[data-amount]');
  if (amount) {
    const input = document.querySelector('#amount');
    input.value = amount.dataset.amount;
    input.focus();
  }
});

// Install before repricing so typed or pasted quantities cannot inflate the total.
for (const input of document.querySelectorAll('input[type="number"][name="quantity"][max]')) {
  input.addEventListener('input', () => {
    if (input.validity.rangeOverflow) {
      input.value = input.max;
      input.setCustomValidity('Quantity adjusted to the order limit. Please review your total.');
      input.reportValidity();
      input.setCustomValidity('');
    }
  });
}

for (const checkout of document.querySelectorAll('[data-unit-price]')) {
  const quantity = checkout.elements.quantity;
  const total = checkout.querySelector('[data-order-total]');
  const submit = checkout.querySelector('[data-order-pay]');
  const warning = checkout.querySelector('[data-funds-warning]');
  const unit = Number(checkout.dataset.unitPrice);
  const balance = warning ? Number(checkout.dataset.balance) : Infinity;
  const format = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 6, useGrouping: false });

  function updateQuantity() {
    for (const button of checkout.querySelectorAll('[data-step]')) {
      button.disabled = button.dataset.step === '1'
        ? quantity.valueAsNumber >= Number(quantity.max)
        : quantity.valueAsNumber <= Number(quantity.min);
    }
    const sum = unit * Number(quantity.value);
    const valid = quantity.checkValidity();
    const short = valid && sum - balance > 0.00000001;
    total.textContent = valid ? format.format(sum) : '—';
    const settlement = checkout.querySelector('[data-settlement-total]');
    if (settlement) settlement.textContent = total.textContent;
    const estimate = checkout.querySelector('[data-rate]');
    if (estimate) estimate.textContent = valid ? '≈ ₦'+Math.round(sum*Number(estimate.dataset.rate)).toLocaleString('en-US') : '';
    submit.disabled = !valid || short;
    if (warning) warning.hidden = !short;
  }

  function changeQuantity() {
    updateQuantity();
    if (!quantity.checkValidity()) return;
    const payment = checkout.closest('[data-checkout-methods]');
    if (!payment) return;
    for (const link of payment.querySelectorAll('[data-checkout-resume]')) {
      const url = new URL(link.href);
      url.searchParams.set('quantity', quantity.value);
      link.href = url.href;
    }
    for (const form of payment.querySelectorAll('[data-unit-price]')) {
      if (form === checkout) continue;
      form.elements.quantity.value = quantity.value;
      form.dispatchEvent(new Event('reprice'));
    }
  }

  for (const control of checkout.querySelectorAll('[data-step]')) {
    control.addEventListener('click', () => {
      if (control.dataset.step === '1') quantity.stepUp();
      else quantity.stepDown();
      changeQuantity();
    });
  }
  quantity.addEventListener('input', changeQuantity);
  checkout.addEventListener('reprice', updateQuantity);
  updateQuantity();
}

const paymentOptions = document.querySelector('[data-checkout-methods]');
if (paymentOptions) {
  const choices = paymentOptions.querySelector('[data-checkout-choices]');
  if (choices) {
    const buttons = choices.querySelectorAll('[data-checkout-method]');
    const panels = paymentOptions.querySelectorAll('[data-checkout-panel]');
    function choosePayment(method) {
      for (const button of buttons) {
        button.setAttribute('aria-pressed', String(button.dataset.checkoutMethod === method));
      }
      for (const panel of panels) {
        panel.hidden = panel.dataset.checkoutPanel !== method;
      }
    }
    choices.hidden = false;
    choosePayment(paymentOptions.dataset.initialMethod);
    choices.addEventListener('click', (event) => {
      const button = event.target.closest('[data-checkout-method]');
      if (button) choosePayment(button.dataset.checkoutMethod);
    });
  }
}

const helpTopics = document.querySelector('[data-help-topics]');
if (helpTopics) {
  const search = helpTopics.querySelector('[data-help-search]');
  const requestedTopic = document.getElementById(window.location.hash.slice(1));
  if (requestedTopic?.matches('details') && helpTopics.contains(requestedTopic)) requestedTopic.open = true;
  helpTopics.querySelector('[data-help-controls]').hidden = false;
  const topics = helpTopics.querySelectorAll('details');
  const empty = helpTopics.querySelector('[data-help-empty]');
  search.addEventListener('input', () => {
    const words = search.value.toLowerCase().trim().split(/\s+/);
    let found = false;
    for (const topic of topics) {
      const content = topic.textContent.toLowerCase();
      topic.hidden = !words.every(word => content.includes(word));
      if (!topic.hidden) found = true;
    }
    empty.hidden = found;
  });
}

const catalogue = document.querySelector('[data-catalogue]');
if (catalogue) {
  const form = catalogue.querySelector('[data-catalogue-form]');
  const query = form.elements.q;
  const sort = catalogue.querySelector('[data-sort-picker]');
  const stock = catalogue.querySelector('[data-stock-picker]');
  let controller;
  let timer;

  function catalogueUrl(options) {
    const url = new URL(form.action);
    for (const [key, value] of options) {
      if (value) url.searchParams.set(key, value);
    }
    return url;
  }

  async function refreshCatalogue() {
    clearTimeout(timer);
    controller?.abort();
    const request = new AbortController();
    controller = request;
    const target = catalogueUrl(new FormData(form));
    const results = catalogue.querySelector('[data-results]');
    results.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch(target, { signal: request.signal });
      if (!response.ok) throw new Error('Catalogue request failed');
      const parsed = new DOMParser().parseFromString(await response.text(), 'text/html');
      const next = parsed.querySelector('[data-results]');
      if (!next) throw new Error('Catalogue results unavailable');
      if (request.signal.aborted) return;
      if (observer) results.querySelectorAll('[data-scene]').forEach(host => observer.unobserve(host));
      results.replaceWith(next);
      renderCoverScenes(next);
      bindTileTilt(next);
      bindPasses(next);
      feedback.textContent = next.querySelector('[data-result-count]')?.textContent ?? '';
      for (const category of catalogue.querySelectorAll('[data-category]')) {
        const state = new FormData(form);
        state.set('group', category.dataset.category);
        state.delete('subgroup');
        category.href = catalogueUrl(state);
        if (category.dataset.category === form.elements.group.value) category.setAttribute('aria-current', 'true');
        else category.removeAttribute('aria-current');
      }
      history.replaceState(null, '', target);
    } catch (error) {
      if (error.name !== 'AbortError') window.location.assign(target);
    } finally {
      if (!request.signal.aborted) results.setAttribute('aria-busy', 'false');
    }
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    void refreshCatalogue();
  });
  query.addEventListener('input', () => {
    controller?.abort();
    clearTimeout(timer);
    timer = setTimeout(refreshCatalogue, 250);
  });
  sort.addEventListener('change', () => {
    void refreshCatalogue();
  });
  stock.addEventListener('change', () => void refreshCatalogue());
  catalogue.addEventListener('click', (event) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('[data-category], [data-subgroup], [data-clear-filters]');
    if (!link) return;
    event.preventDefault();
    if (form.elements.subgroup) form.elements.subgroup.value = link.dataset.subgroup || '';
    if (link.hasAttribute('data-category')) form.elements.group.value = link.dataset.category;
    if (link.hasAttribute('data-clear-filters')) {
      query.value = '';
      form.elements.group.value = '';
      stock.value = '';
      sort.value = '';
      query.focus();
    }
    void refreshCatalogue();
  });
  const focusSearch = () => {
    if (location.hash === '#catalogue-search') query.focus({ preventScroll: true });
  };
  window.addEventListener('hashchange', focusSearch);
  focusSearch();
}

const expiry = document.querySelector('[data-seconds-left]');
if (expiry) {
  const startedAt = performance.now();
  function showTime() {
    const seconds = Math.max(0, Math.ceil(Number(expiry.dataset.secondsLeft) - (performance.now() - startedAt) / 1000));
    if (seconds === 0) {
      document.querySelector('[data-payment-instructions]').hidden = true;
      document.querySelector('[data-expired-message]').hidden = false;
      return;
    }
    expiry.textContent = 'Send within ' + Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
    setTimeout(showTime, 1000);
  }
  showTime();
}

const deposit = document.querySelector('[data-deposit-watch]');
if (deposit) {
  const checkStatus = async () => {
    if (document.visibilityState !== 'visible') return;
    try {
      const response = await fetch(deposit.dataset.depositWatch, { cache: 'no-store' });
      if (response.ok && (await response.json()).status !== deposit.dataset.currentStatus) location.reload();
    } catch {
      // The page remains usable and the next check can retry.
    }
  };
  setInterval(checkStatus, 15000);
  document.addEventListener('visibilitychange', checkStatus);
}

let pendingButton;
let pendingForm;
for (const form of document.querySelectorAll('form[method="post"]')) {
  form.addEventListener('submit', (event) => {
    if (pendingForm) {
      event.preventDefault();
      return;
    }
    pendingForm = form;
    pendingButton = event.submitter;
    form.setAttribute('aria-busy', 'true');
    if (pendingButton) {
      // Disabled submitters lose their name/value before the browser builds FormData.
      // pendingForm already prevents a second submission.
      if (!pendingButton.name) pendingButton.disabled = true;
      pendingButton.classList.add('submitting');
    }
  });
}
window.addEventListener('pageshow', () => {
  pendingForm?.removeAttribute('aria-busy');
  if (pendingButton) {
    pendingButton.disabled = false;
    pendingButton.classList.remove('submitting');
  }
  pendingForm = pendingButton = null;
});

const accountLayout = document.querySelector('[data-account-layout]');
if (accountLayout) {
  const drawer = accountLayout.querySelector('#account-drawer');
  const openDrawer = accountLayout.querySelector('[data-account-drawer-open]');
  const closeDrawer = accountLayout.querySelector('[data-account-drawer-close]');

  if (typeof drawer.showModal === 'function') {
    accountLayout.classList.add('drawer-ready');
    openDrawer.hidden = false;
    openDrawer.addEventListener('click', () => {
      drawer.showModal();
      openDrawer.setAttribute('aria-expanded', 'true');
    });
    closeDrawer.addEventListener('click', () => drawer.close());
    drawer.addEventListener('click', (event) => {
      if (event.target === drawer) drawer.close();
    });
    drawer.addEventListener('close', () => {
      openDrawer.setAttribute('aria-expanded', 'false');
    });
    window.matchMedia('(max-width: 860px)').addEventListener('change', (event) => {
      if (!event.matches && drawer.open) drawer.close();
    });
  }
}

const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
const repeatArt = (n, fn) => Array.from({ length: n }, (_, i) => fn(i)).join('');
const sceneBuilders = [
  () => repeatArt(66, (j) => {
    const h = 13 + Math.abs(Math.cos(j * 0.21) * 56 + Math.sin(j * 0.83) * 26 + Math.cos(j * 1.9) * 15);
    return `<rect x="${j * 8}" y="${125 - h / 2}" width="4" height="${h}" rx="2"/>`;
  }),
  () => repeatArt(12, (j) => `<rect x="${143 - j * 25}" y="${62 - j * 13}" width="${244 + j * 50}" height="${126 + j * 26}" rx="26" fill="none" stroke="currentColor" stroke-width="2" transform="rotate(-15 265 125)"/>`),
  () => repeatArt(27, (j) => `<path d="M-10 ${160 + j * 5}L63 ${73 + j * 5} 92 ${96 + j * 5} 136 ${46 + j * 6} 280 ${190 + j * 4} 400 ${88 + j * 5} 436 ${120 + j * 5} 488 ${61 + j * 6} 540 ${136 + j * 5}" fill="none" stroke="currentColor" stroke-width="1.4"/>`),
  () => `<g transform="rotate(-18 265 125)">${repeatArt(7, (j) => repeatArt(5, (k) => `<rect x="${k * 155 - 100 + (j % 2) * 66}" y="${j * 49 - 39}" width="147" height="39" rx="7" opacity="${0.08 + ((j * 3 + k * 5) % 7) * 0.065}"/>`))}<path d="M112 -30V290" stroke="white" stroke-width="3"/></g>`,
  () => repeatArt(26, (j) => `<path d="M-20 ${56 + j * 5} C160 ${-160 + j * 11} 360 ${320 + j * 8} 550 ${50 + j * 5}" fill="none" stroke="currentColor" stroke-width="2"/>`),
];

const stars = repeatArt(75, (j) => `<circle cx="${(j * 143) % 529}" cy="${(j * j * 17) % 247}" r="${(j % 4) * 0.45}" fill="white" opacity=".55"/>`);
const scenes = new Map();
function drawScene(host) {
  if (host.dataset.rendered) return;
  const idx = Math.abs(Number(host.dataset.scene) || 0) % sceneBuilders.length;
  if (!scenes.has(idx)) scenes.set(idx, `<svg class="scene" aria-hidden="true" viewBox="0 0 530 250" fill="currentColor"><g opacity=".55">${sceneBuilders[idx]()}</g>${stars}</svg>`);
  host.innerHTML = scenes.get(idx);
  host.dataset.rendered = '1';
}
const observer = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
  for (const entry of entries) if (entry.isIntersecting) {
    drawScene(entry.target);
    observer.unobserve(entry.target);
  }
}, { rootMargin: '300px' }) : null;
function renderCoverScenes(scope = document) {
  for (const host of scope.querySelectorAll('[data-scene]')) {
    if (observer) observer.observe(host);
    else drawScene(host);
  }
}

function bindTileTilt(scope = document) {
  for (const tile of scope.querySelectorAll('[data-product-tile]')) {
    if (tile.dataset.tiltBound) continue;
    tile.dataset.tiltBound = '1';
    tile.addEventListener('pointermove', (event) => {
      if (motionQuery.matches || event.pointerType !== 'mouse') return;
      const rect = tile.getBoundingClientRect();
      tile.style.setProperty('--x', `${((event.clientX - rect.left) / rect.width - 0.5) * 10}px`);
      tile.style.setProperty('--y', `${((event.clientY - rect.top) / rect.height - 0.5) * 10}px`);
    });
    tile.addEventListener('pointerleave', () => {
      tile.style.removeProperty('--x');
      tile.style.removeProperty('--y');
    });
  }
}

// Catalogue filtering imports fresh server-rendered cards. Bind each gallery
// locally so replacing results also releases its controls and selection.
function bindPasses(scope = document) {
  for (const node of scope.querySelectorAll('[data-tint]')) {
    const tint = node.dataset.tint;
    if (!/^#[0-9a-f]{6}$/i.test(tint)) continue;
    node.style.setProperty('--mid', tint);
    node.style.setProperty('--deep', 'color-mix(in srgb,' + tint + ' 26%,#080a0e)');
    node.style.setProperty('--tone', 'color-mix(in srgb,' + tint + ' 48%,#080a0e)');
    node.style.setProperty('--c', 'color-mix(in srgb,' + tint + ' 45%,white)');
  }
  for (const gallery of scope.querySelectorAll('[data-gallery]')) {
    const stage = gallery.querySelector('.sm-stage');
    const cards = Array.from(stage.children);
    const picks = Array.from(gallery.querySelectorAll('.sm-pick'));
    const controls = gallery.querySelectorAll('[data-move]');
    const open = gallery.querySelector('.sm-open');
    const status = gallery.querySelector('.sm-status');
    let list = [], current;
    function select(card) {
      current = card;
      const count = list.length;
      const index = list.indexOf(card);
      gallery.hidden = !count;
      if (!count) return;
      const style = getComputedStyle(card);
      gallery.style.setProperty('--glow',style.getPropertyValue('--c'));
      gallery.style.setProperty('--active-tone',style.getPropertyValue('--tone'));
      list.forEach((entry,i) => {
        let d = i-index;
        if (d > count/2) d -= count;
        if (d < -count/2) d += count;
        entry.dataset.slot = Math.abs(d)>2 ? 'off' : String(d);
        entry.tabIndex = d ? -1 : 0;
      });
      picks.forEach((pick,i) => pick.toggleAttribute('data-featured', cards[i] === card));
      controls.forEach(button => {button.hidden = count < 2;});
      const title = card.querySelector('.sm-title').textContent;
      const available = card.dataset.available === 'true';
      open.href = card.href;
      open.textContent = 'View ' + title + (available ? ' plan' : ' details');
      status.textContent = (index+1)+' / '+count+'  ·  '+title+'  ·  '+(card.dataset.stockLabel || (available?'In stock':'Sold out'));
    }
    function refresh() {
      list = cards.filter((card,i) => {
        picks[i].hidden = card.hidden;
        return !card.hidden;
      });
      select(list.includes(current) ? current : list[0]);
    }
    function step(delta) {
      if (list.length < 2) return;
      select(list[(list.indexOf(current)+delta+list.length)%list.length]);
    }
    controls.forEach(button => button.addEventListener('click',()=>step(Number(button.dataset.move))));
    gallery.addEventListener('keydown',event => {
      if (event.target.closest('.sm-rail') || !['ArrowLeft','ArrowRight'].includes(event.key)
          || event.altKey || event.metaKey || event.ctrlKey) return;
      event.preventDefault();
      step(event.key === 'ArrowRight' ? 1 : -1);
      if (stage.contains(event.target)) current.focus({preventScroll:true});
    });
    let start, swiped = false;
    stage.addEventListener('pointerdown', event => {
      if (!event.isPrimary || event.button !== 0) return;
      start = event;
      swiped = false;
      event.target.setPointerCapture(event.pointerId);
    });
    stage.addEventListener('pointercancel', () => {start = null;});
    stage.addEventListener('pointerup', event => {
      if (!start || start.pointerId !== event.pointerId) return;
      const dx = event.clientX-start.clientX, dy = event.clientY-start.clientY;
      start = null;
      if (Math.abs(dx) > Math.max(38,Math.abs(dy)*1.3)) {
        swiped = true;
        step(dx < 0 ? 1 : -1);
      }
    });
    stage.addEventListener('click',event => {
      if (swiped && event.detail) event.preventDefault();
      swiped = false;
    },true);
    gallery.addEventListener('filterpasses',refresh);
    refresh();
    gallery.dataset.ready = 'true';
  }
}

for (const display of document.querySelectorAll('.sm-display')) {
  const button = display.querySelector('.sm-flip');
  button.hidden = false;
  button.addEventListener('click', () => {
    const flipped = display.classList.toggle('sm-turned');
    button.setAttribute('aria-pressed',String(flipped));
  });
  display.addEventListener('pointermove',event=>{
    if (motionQuery.matches || event.pointerType !== 'mouse') return;
    const r = display.getBoundingClientRect();
    display.style.setProperty('--rx', (0.5-(event.clientY-r.top)/r.height)*18+'deg');
    display.style.setProperty('--ry', ((event.clientX-r.left)/r.width-0.5)*26+'deg');
  });
  display.addEventListener('pointerleave',()=>{
    display.style.removeProperty('--rx');
    display.style.removeProperty('--ry');
  });
}

bindPasses();
renderCoverScenes();
bindTileTilt();

const heroStage = document.querySelector('[data-hero-stage]');
if (heroStage) {
  const canvas = heroStage.querySelector('[data-hero-canvas]');
  const ctx = canvas?.getContext('2d');
  const deck = heroStage.querySelector('[data-deck]');
  const pass = heroStage.querySelector('[data-deck-pass]');
  const dotsWrap = heroStage.querySelector('[data-deck-dots]');
  const prevBtn = heroStage.querySelector('[data-deck-prev]');
  const nextBtn = heroStage.querySelector('[data-deck-next]');
  const slides = Array.from(heroStage.querySelectorAll('.deck-slide-data')).map((el) => ({
    href: el.dataset.href,
    title: el.dataset.title,
    group: el.dataset.group,
    price: el.dataset.price, estimate: el.dataset.estimate,
    term: el.dataset.term,
    tone: el.dataset.tone || '#00784d',
    accent: el.dataset.accent || '#60fba4',
    mark: el.firstElementChild,
  }));

  let index = 0;
  let px = 0;
  let py = 0;
  let lastFrame = 0;
  let touchX = 0;

  function applySlide(step = 0, animate = false) {
    if (!slides.length) return;
    index = (index + step + slides.length) % slides.length;
    const slide = slides[index];
    heroStage.style.setProperty('--accent', slide.accent);
    heroStage.style.setProperty('--tone', slide.tone);
    if (pass) {
      pass.href = slide.href;
      const label = document.createElement('span');
      label.textContent = slide.title;
      const mark = slide.mark?.cloneNode(true);
      if (mark) {
        const gradient = mark.querySelector('linearGradient');
        if (gradient) {
          gradient.id = 'lov-hero';
          mark.querySelector('path')?.setAttribute('fill', 'url(#lov-hero)');
        }
      }
      pass.querySelector('[data-pass-title]').replaceChildren(...(mark ? [mark, label] : [label]));
      pass.querySelector('[data-pass-group]').textContent = slide.group;
      pass.querySelector('[data-pass-term]').textContent = [slide.term, slide.estimate].filter(Boolean).join(' · ');
      const currency = document.createElement('i');
      currency.textContent = 'USD';
      pass.querySelector('[data-pass-price]').replaceChildren(slide.price + ' ', currency);
      if (animate && !motionQuery.matches && typeof pass.animate === 'function') {
        pass.animate(
          [
            { transform: 'translate3d(-10%,12%,70px) rotate(-12deg)', opacity: 0 },
            { transform: 'translateZ(1px)', opacity: 1 },
          ],
          { duration: 600, easing: 'cubic-bezier(.16,1,.3,1)' },
        );
      }
    }
    if (dotsWrap) {
      for (const dot of dotsWrap.querySelectorAll('[data-deck-dot]')) {
        dot.classList.toggle('on', Number(dot.dataset.deckDot) === index);
      }
    }
    paintWaves(0);
  }

  function resizeCanvas() {
    if (!canvas) return;
    canvas.width = canvas.offsetWidth;
    canvas.height = canvas.offsetHeight;
    paintWaves(0);
  }

  function paintWaves(time) {
    if (!canvas || !ctx) return;
    const w = canvas.width;
    const h = canvas.height;
    if (!w || !h) return;
    const mobile = w <= 820;
    const t = time * 0.00055;
    const sy = motionQuery.matches ? 0 : Math.min(650, window.scrollY);
    if (deck) {
      deck.style.translate = `${px * 15}px ${py * 11 - sy * 0.065}px`;
    }
    const dark = document.documentElement.dataset.theme === 'dark';
    const slide = slides[index];
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = slide ? (dark ? slide.accent : slide.tone) : '#60fba4';
    ctx.lineWidth = 0.85;
    for (let i = 0; i < 54; i++) {
      const q = i / 54;
      ctx.beginPath();
      ctx.globalAlpha = (dark ? 0.12 + 0.42 * q : 0.08 + 0.24 * q);
      for (let x = 0; x <= w + 6; x += 6) {
        const u = x / w;
        const y =
          h * (mobile ? 0.73 : 0.55) +
          sy * 0.12 +
          py * 24 +
          Math.sin(u * 6 + t * 0.7 + q * 2 + px * 0.15) * (mobile ? 64 : 112) +
          Math.cos(u * 9 - t * 0.6 + q * 0.7) * (mobile ? 33 : 75) +
          (q - 0.5) * 110;
        ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
  }

  function loop(t) {
    if (canvas && !motionQuery.matches && window.scrollY < canvas.height + 90 && t - lastFrame > 32) {
      paintWaves(t);
      lastFrame = t;
    }
    requestAnimationFrame(loop);
  }

  heroStage.addEventListener('pointermove', (event) => {
    if (event.pointerType === 'mouse' && !motionQuery.matches) {
      px = (event.clientX / window.innerWidth) * 2 - 1;
      py = (event.clientY / window.innerHeight) * 2 - 1;
    }
  });
  motionQuery.addEventListener('change', () => {
    px = 0;
    py = 0;
    paintWaves(0);
  });
  window.addEventListener('resize', resizeCanvas);
  prevBtn?.addEventListener('click', () => applySlide(-1, true));
  nextBtn?.addEventListener('click', () => applySlide(1, true));
  dotsWrap?.addEventListener('click', (event) => {
    const dot = event.target.closest('[data-deck-dot]');
    if (!dot) return;
    const target = Number(dot.dataset.deckDot);
    if (target !== index) applySlide(target - index, true);
  });
  deck?.addEventListener('touchstart', (event) => {
    touchX = event.touches[0].clientX;
  }, { passive: true });
  deck?.addEventListener('touchend', (event) => {
    const diff = touchX - event.changedTouches[0].clientX;
    if (Math.abs(diff) > 45) applySlide(Math.sign(diff), true);
  });

  resizeCanvas();
  applySlide(0, false);
  requestAnimationFrame(loop);
}

const homeShop = document.querySelector('[data-home-shop]');
if (homeShop) {
  const filters = homeShop.querySelector('[data-home-filters]');
  const searchInput = homeShop.querySelector('[data-home-search]');
  const tiles = Array.from(homeShop.querySelectorAll('[data-product-tile]'));
  const moreTile = homeShop.querySelector('[data-home-more]');
  const emptyNotice = homeShop.querySelector('[data-home-empty]');
  let activeGroup = 'All';

  function filterHome() {
    const query = (searchInput?.value || '').trim().toLowerCase();
    let visible = 0;
    for (const tile of tiles) {
      const groupMatch = activeGroup === 'All' || tile.dataset.group === activeGroup;
      const textMatch = !query || (tile.dataset.search || '').includes(query);
      const show = groupMatch && textMatch;
      tile.hidden = !show;
      if (show) visible += 1;
    }
    homeShop.querySelector('[data-gallery]')?.dispatchEvent(new Event('filterpasses'));
    if (moreTile) moreTile.hidden = activeGroup !== 'All' || Boolean(query);
    if (emptyNotice) emptyNotice.hidden = visible > 0;
  }

  filters?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-filter]');
    if (!button) return;
    activeGroup = button.dataset.filter;
    for (const el of filters.querySelectorAll('[data-filter]')) {
      const active = el === button;
      el.classList.toggle('active', active);
      el.setAttribute('aria-pressed', String(active));
    }
    filterHome();
  });
  searchInput?.addEventListener('input', filterHome);
}
