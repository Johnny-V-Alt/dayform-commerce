(() => {
  const root = document.getElementById('content_inner');
  const feedback = document.getElementById('cart-feedback');
  const recovery = document.getElementById('cart-recovery');
  if (!root || !feedback) return;
  let busy = false;
  const refreshControls = () => {
    root.querySelectorAll('[data-quantity-step]').forEach(button => {
      button.hidden = false;
      const input = button.closest('.cart-stepper').querySelector('input');
      button.disabled = button.dataset.quantityStep === '-1' && (!input.value || Number(input.value) <= 1);
    });
    const dirty = [...root.querySelectorAll('.cart-line')].some(line => line.querySelector('[data-cart-quantity]').value !== line.dataset.savedQuantity);
    const note = root.querySelector('[data-cart-draft-note]');
    if (note) note.hidden = !dirty;
  };
  root.addEventListener('input', event => { if (event.target.matches('[data-cart-quantity]')) refreshControls(); });
  root.addEventListener('click', event => {
    const button = event.target.closest('[data-quantity-step]');
    if (!button || busy) return;
    const input = button.closest('.cart-stepper').querySelector('input');
    const current = Number(input.value);
    if (!Number.isInteger(current)) return;
    const next = current + Number(button.dataset.quantityStep);
    if (next < 1) return;
    input.value = String(next);
    refreshControls();
  });
  document.addEventListener('submit', async event => {
    const form = event.target;
    if (!form.matches('#basket_formset') || !window.fetch || !window.AbortController) return;
    event.preventDefault();
    if (busy) return;
    const fields = new FormData(form);
    if (event.submitter?.name) fields.append(event.submitter.name, event.submitter.value);
    const payload = new URLSearchParams(fields);
    const allControls = [...document.querySelectorAll('#basket_formset input, #basket_formset button, button[form="basket_formset"]')];
    const disabledBefore = allControls.map(control => control.disabled);
    busy = true;
    root.setAttribute('aria-busy', 'true');
    allControls.forEach(control => { control.disabled = true; });
    feedback.hidden = false;
    feedback.setAttribute('role', 'status');
    feedback.textContent = 'Updating your basket…';
    recovery.hidden = true;
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 15000);
    try {
      const response = await fetch(form.action, {method:'POST', body:payload, credentials:'same-origin', headers:{'X-Requested-With':'XMLHttpRequest'}, signal:controller.signal});
      if (!response.ok) { const error = new Error('HTTP failure'); error.status = response.status; throw error; }
      const data = await response.json();
      if (typeof data.content_html !== 'string') throw new Error('Unexpected response');
      root.innerHTML = data.content_html;
      refreshControls();
      const invalid = root.querySelector('[data-cart-state]')?.dataset.hasErrors === 'true';
      feedback.setAttribute('role', invalid ? 'alert' : 'status');
      feedback.textContent = invalid ? 'Please correct the item messages. Totals show saved quantities.' : 'Basket updated. Saved quantities and totals are shown below.';
      const errorSummary = root.querySelector('.cart-error-summary');
      if (errorSummary) errorSummary.focus();
      else feedback.focus();
      if (data.checkout_url && !invalid) window.location.assign(data.checkout_url);
    } catch (error) {
      feedback.setAttribute('role', 'alert');
      feedback.textContent = error.status === 403 ? 'Your session could not be verified. Refresh the saved basket and try again.' : 'We couldn’t confirm the update. Your edits are still here. Try again or refresh to check the saved basket.';
      recovery.hidden = false;
      feedback.focus();
    } finally {
      window.clearTimeout(timeout);
      busy = false;
      root.removeAttribute('aria-busy');
      allControls.forEach((control, index) => { if (control.isConnected) control.disabled = disabledBefore[index]; });
      refreshControls();
    }
  });
  refreshControls();
})();
