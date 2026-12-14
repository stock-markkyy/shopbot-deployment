const preview = document.querySelector('[data-card-preview]');
const photo = preview?.querySelector('[data-preview-image]');
const upload = document.querySelector('input[name="image"]');
const remove = document.querySelector('input[name="remove_image"]');

if (photo && upload) {
  const savedImage = photo.getAttribute('src');
  let selectionUrl;

  function updatePreview() {
    if (selectionUrl) {
      URL.revokeObjectURL(selectionUrl);
      selectionUrl = null;
    }

    const file = upload.files[0];
    if (file && ['image/jpeg', 'image/png', 'image/webp'].includes(file.type) && file.size <= 5 * 1024 * 1024) {
      selectionUrl = URL.createObjectURL(file);
    }
    const src = remove?.checked ? null : selectionUrl || savedImage;
    if (src) photo.src = src;
    else photo.removeAttribute('src');
    photo.hidden = !src;
    preview.classList.toggle('with-background', Boolean(src));
  }

  upload.addEventListener('change', () => {
    if (upload.files.length && remove) remove.checked = false;
    updatePreview();
  });
  remove?.addEventListener('change', () => {
    if (remove.checked) upload.value = '';
    updatePreview();
  });
}
