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

for (const checkout of document.querySelectorAll('[data-unit-price]')) {
  const quantity = checkout.elements.quantity;
  const total = checkout.querySelector('[data-order-total]');
  const submit = checkout.querySelector('[data-order-pay]');
  const warning = checkout.querySelector('[data-funds-warning]');
  const unit = Number(checkout.dataset.unitPrice);
  const balance = warning ? Number(checkout.dataset.balance) : Infinity;
  const format = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 6, useGrouping: false });

  function updateQuantity() {
    const sum = unit * Number(quantity.value);
    const valid = quantity.checkValidity();
    const short = valid && sum - balance > 0.00000001;
    total.textContent = valid ? format.format(sum) : '—';
    submit.disabled = !valid || short;
    if (warning) warning.hidden = !short;
  }

  function changeQuantity() {
    updateQuantity();
    if (!quantity.checkValidity()) return;
    const payment = checkout.closest('[data-checkout-methods]');
    if (!payment) return;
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
      results.replaceWith(next);
      feedback.textContent = next.querySelector('[data-result-count]')?.textContent ?? '';
      for (const category of catalogue.querySelectorAll('[data-category]')) {
        const state = new FormData(form);
        state.set('group', category.dataset.category);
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
    const link = event.target.closest('[data-category], [data-clear-filters]');
    if (!link) return;
    event.preventDefault();
    if (link.hasAttribute('data-category')) form.elements.group.value = link.dataset.category;
    if (link.hasAttribute('data-clear-filters')) {
      query.value = '';
      form.elements.group.value = '';
      stock.checked = false;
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
      pendingButton.disabled = true;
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
