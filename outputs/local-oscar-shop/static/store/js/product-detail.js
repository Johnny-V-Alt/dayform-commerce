(() => {
  document.querySelectorAll('[data-product-gallery]').forEach(gallery => {
    const main = gallery.querySelector('[data-gallery-main]');
    const open = gallery.querySelector('[data-gallery-open]');
    if (!main || !open) return;
    const caption = gallery.querySelector('[data-gallery-caption]');
    const position = gallery.querySelector('[data-gallery-position]');
    const thumbs = [...gallery.querySelectorAll('[data-gallery-thumb]')];
    thumbs.forEach((thumb, index) => {
      thumb.addEventListener('click', event => {
        event.preventDefault();
        main.src = thumb.dataset.src;
        main.alt = thumb.dataset.caption;
        open.href = thumb.href;
        caption.textContent = thumb.dataset.caption;
        thumbs.forEach(item => item.removeAttribute('aria-current'));
        thumb.setAttribute('aria-current', 'true');
        if (position) position.textContent = `Image ${index + 1} of ${thumbs.length}`;
      });
      thumb.addEventListener('keydown', event => {
        if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
        event.preventDefault();
        const next = thumbs[(index + (event.key === 'ArrowRight' ? 1 : thumbs.length - 1)) % thumbs.length];
        next.focus();
        next.click();
      });
    });
    const dialog = gallery.querySelector('dialog');
    if (!dialog || typeof dialog.showModal !== 'function') return;
    gallery.querySelector('[data-zoom-label]').hidden = false;
    open.addEventListener('click', event => {
      event.preventDefault();
      const zoom = dialog.querySelector('[data-gallery-zoom]');
      zoom.src = open.href;
      zoom.alt = main.alt;
      dialog.querySelector('[data-gallery-zoom-caption]').textContent = caption.textContent;
      dialog.showModal();
    });
    dialog.querySelector('.pdp-dialog-close').addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', event => {
      if (event.target !== dialog) return;
      const bounds = dialog.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
    });
    dialog.addEventListener('close', () => open.focus());
  });
})();
