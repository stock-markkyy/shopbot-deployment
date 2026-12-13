const checkout = document.querySelector('[data-unit-price]');
if (checkout) {
  const quantity = checkout.elements.quantity;
  const total = checkout.querySelector('[data-order-total]');
  quantity.addEventListener('input', () => {
    const value = Number(quantity.value);
    total.textContent = Number.isFinite(value) && value > 0 ? (Number(checkout.dataset.unitPrice) * value).toFixed(2) : '—';
  });
}
for (const button of document.querySelectorAll('[data-copy-item]')) {
  button.addEventListener('click', async () => {
    const item = button.parentElement.querySelector('pre').textContent;
    try {
      await navigator.clipboard.writeText(item);
      button.textContent = 'Copied';
    } catch {
      button.textContent = 'Select item to copy';
    }
  });
}
