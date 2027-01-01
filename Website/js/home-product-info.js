/* Homepage product guidance. No network, storage, form or transaction access. */
(() => {
  'use strict';
  const choices = [...document.querySelectorAll('.product-choice')];
  const canHover = window.matchMedia('(hover: hover) and (pointer: fine)');
  let active = null;
  let reason = null;

  function close() {
    if (!active) return;
    active.panel.hidden = true;
    active.panel.removeAttribute('data-placement');
    active.toggle.setAttribute('aria-expanded', 'false');
    active.choice.classList.remove('is-info-open');
    if (active.wrap) active.wrap.classList.remove('product-info-open');
    active = null;
    reason = null;
  }

  function open(entry, why) {
    if (active !== entry) {
      close();
      active = entry;
      entry.panel.hidden = false;
      entry.toggle.setAttribute('aria-expanded', 'true');
      entry.choice.classList.add('is-info-open');
      if (entry.wrap) entry.wrap.classList.add('product-info-open');
    }
    reason = why;
    // Prefer the area above if there is room and the bubble would go off-screen.
    if (canHover.matches && entry.wrap) {
      entry.panel.removeAttribute('data-placement');
      const bubble = entry.panel.getBoundingClientRect();
      const link = entry.anchor.getBoundingClientRect();
      if (bubble.bottom > window.innerHeight && link.top >= bubble.height) {
        entry.panel.setAttribute('data-placement', 'above');
      }
    }
  }

  for (const choice of choices) {
    const anchor = choice.querySelector(':scope > a.button');
    const toggle = choice.querySelector(':scope > button.product-info-toggle');
    const panel = choice.querySelector(':scope > .product-info-panel');
    if (!anchor || !toggle || !panel) continue;
    const entry = {choice, anchor, toggle, panel, wrap: choice.closest('.button-wrap')};
    anchor.addEventListener('pointerenter', event => {
      if (canHover.matches && event.pointerType !== 'touch' && !(active === entry && reason === 'focus')) open(entry, 'hover');
    });
    choice.addEventListener('pointerleave', () => {
      if (active === entry && reason === 'hover') close();
    });
    anchor.addEventListener('focus', () => {
      if (anchor.matches(':focus-visible')) open(entry, 'focus');
    });
    choice.addEventListener('focusout', event => {
      // A touch disclosure stays open until a completed click or Escape. Closing
      // it on focusout could move the next touch target before its click fires.
      if (active === entry && reason === 'focus' && !choice.contains(event.relatedTarget)) close();
    });
    toggle.addEventListener('click', () => {
      if (active === entry && reason === 'toggle') close();
      else open(entry, 'toggle');
    });
  }
  // Wait for the click: dismissing at pointerdown can shift an inline bubble's
  // neighboring button before the user finishes tapping it.
  document.addEventListener('click', event => {
    if (active && !active.choice.contains(event.target)) close();
  });
  document.addEventListener('keydown', event => {
    if (active && (event.key === 'Escape' || (event.key === 'Tab' && reason === 'toggle'))) close();
  });
  if (typeof canHover.addEventListener === 'function') canHover.addEventListener('change', close);
  else if (typeof canHover.addListener === 'function') canHover.addListener(close);
  document.body.classList.add('product-info-ready');
})();
