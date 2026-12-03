(() => {
  const addressForm = document.querySelector('.checkout-address-form');
  if (addressForm) {
    addressForm.querySelector('[name="country"]')?.addEventListener('change', () => {
      addressForm.requestSubmit(addressForm.querySelector('[name="refresh_country"]'));
    });
  }
  document.querySelector('.checkout-error-summary')?.focus();
  const confirm = document.querySelector('.checkout-confirm-form');
  if (confirm) {
    const buttons = [...confirm.querySelectorAll('button')];
    const initialStates = buttons.map(button => button.disabled);
    confirm.addEventListener('submit', event => {
      if (confirm.dataset.submitting) { event.preventDefault(); return; }
      // Disabled submit buttons are omitted from form data. Preserve the
      // selected payment method before preventing double submission.
      const method = document.createElement('input');
      method.type = 'hidden'; method.name = 'payment_method';
      method.value = event.submitter?.value === 'paypal' ? 'paypal' : 'demo';
      method.dataset.selectedPayment = 'true'; confirm.append(method);
      confirm.dataset.submitting = 'true';
      buttons.forEach(button => { button.disabled = true; });
      confirm.querySelector('[data-checkout-submitting]').hidden = false;
    });
    window.addEventListener('pageshow', () => {
      delete confirm.dataset.submitting;
      confirm.querySelector('[data-selected-payment]')?.remove();
      buttons.forEach((button, index) => { button.disabled = initialStates[index]; });
      confirm.querySelector('[data-checkout-submitting]').hidden = true;
    });
  }
})();
