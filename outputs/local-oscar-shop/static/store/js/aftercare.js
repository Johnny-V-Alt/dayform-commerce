(() => {
  const panel = document.getElementById('care-progress');
  if (!panel || panel.dataset.busy !== 'true') return;
  const poll = async () => {
    try {
      const response = await fetch(panel.dataset.url, {credentials: 'same-origin', cache: 'no-store'});
      if (!response.ok) throw new Error('progress unavailable');
      const data = await response.json();
      panel.textContent = data.events.slice(-5).map(e => e.kind + (e.data.name ? ': ' + e.data.name : '')).join(' → ');
      if (!data.busy) { window.location.reload(); return; }
      setTimeout(poll, 2000);
    } catch (_) {
      panel.textContent = 'Progress connection interrupted. Refresh to resume; this is not a completed answer.';
    }
  };
  poll();
})();
