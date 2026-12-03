(() => {
  const panel = document.querySelector('[data-catalogue-filters]');
  if (!panel) return;
  const mobile = window.matchMedia('(max-width:860px)');
  const update = () => { panel.open = !mobile.matches || panel.dataset.hasErrors === 'true'; };
  update();
  mobile.addEventListener('change', update);
})();
