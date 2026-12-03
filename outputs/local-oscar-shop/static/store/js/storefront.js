(() => {
  const toggle = document.querySelector('.menu-toggle');
  const navigation = document.getElementById('mobile-navigation');
  if (!toggle || !navigation) return;
  const mobile = window.matchMedia('(max-width: 860px)');
  const setOpen = (open, restoreFocus = false) => {
    navigation.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
    if (restoreFocus) toggle.focus();
  };
  const updateViewport = () => {
    toggle.hidden = !mobile.matches;
    setOpen(false);
  };
  toggle.addEventListener('click', () => setOpen(toggle.getAttribute('aria-expanded') !== 'true'));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && toggle.getAttribute('aria-expanded') === 'true') setOpen(false, true);
  });
  navigation.addEventListener('click', event => {
    if (event.target.closest('a')) setOpen(false);
  });
  document.addEventListener('click', event => {
    if (!event.target.closest('.store-header') && toggle.getAttribute('aria-expanded') === 'true') setOpen(false);
  });
  mobile.addEventListener('change', updateViewport);
  updateViewport();
})();
