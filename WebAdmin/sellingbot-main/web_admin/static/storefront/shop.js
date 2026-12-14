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

const checkout = document.querySelector('[data-unit-price]');
if (checkout) {
  const quantity = checkout.elements.quantity;
  const total = checkout.querySelector('[data-order-total]');
  const submit = checkout.querySelector('[data-order-pay]');
  const warning = checkout.querySelector('[data-funds-warning]');
  const unit = Number(checkout.dataset.unitPrice);
  const balance = Number(checkout.dataset.balance);
  const format = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 6, useGrouping: false });

  function updateQuantity() {
    const sum = unit * Number(quantity.value);
    const valid = quantity.checkValidity();
    const short = valid && sum - balance > 0.00000001;
    total.textContent = valid ? format.format(sum) : '—';
    submit.disabled = !valid || short;
    warning.hidden = !short;
  }

  for (const control of checkout.querySelectorAll('[data-step]')) {
    control.addEventListener('click', () => {
      if (control.dataset.step === '1') quantity.stepUp();
      else quantity.stepDown();
      updateQuantity();
    });
  }
  quantity.addEventListener('input', updateQuantity);
  updateQuantity();
}

const catalogue = document.querySelector('[data-catalogue]');
if (catalogue) {
  const form = document.querySelector('[data-catalogue-form]');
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
      for (const category of catalogue.querySelectorAll('[data-category]')) {
        const state = new FormData(form);
        state.set('group', category.dataset.category);
        category.href = catalogueUrl(state);
        if (category.dataset.category === form.elements.group.value) category.setAttribute('aria-current', 'true');
        else category.removeAttribute('aria-current');
      }
      const stockState = new FormData(form);
      stockState.set('stock', form.elements.stock.value ? '' : '1');
      stock.href = catalogueUrl(stockState);
      if (form.elements.stock.value) stock.setAttribute('aria-current', 'true');
      else stock.removeAttribute('aria-current');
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
    catalogue.scrollIntoView({ block: 'start' });
  });
  query.addEventListener('input', () => {
    controller?.abort();
    clearTimeout(timer);
    timer = setTimeout(refreshCatalogue, 250);
  });
  sort.addEventListener('change', () => {
    form.elements.sort.value = sort.value;
    void refreshCatalogue();
  });
  catalogue.addEventListener('click', (event) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('[data-category], [data-stock-picker], [data-clear-filters]');
    if (!link) return;
    event.preventDefault();
    if (link.hasAttribute('data-category')) form.elements.group.value = link.dataset.category;
    if (link.hasAttribute('data-stock-picker')) form.elements.stock.value = form.elements.stock.value ? '' : '1';
    if (link.hasAttribute('data-clear-filters')) {
      query.value = '';
      form.elements.group.value = '';
      form.elements.stock.value = '';
      form.elements.sort.value = '';
      sort.value = '';
      query.focus();
    }
    void refreshCatalogue();
  });
}

const expiry = document.querySelector('[data-expiry]');
if (expiry) {
  function showTime() {
    const seconds = Math.max(0, Math.ceil(Number(expiry.dataset.expiry) - Date.now() / 1000));
    if (seconds === 0) {
      expiry.textContent = 'Payment window ended. If you already paid, check the transfer below.';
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
