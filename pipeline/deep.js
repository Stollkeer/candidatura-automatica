// Deep DOM helpers (walk open shadow roots). Injected into pages as window.__deep.
window.__deep = (() => {
  const all = (root = document) => {
    const out = [];
    const walk = (node) => {
      for (const el of node.querySelectorAll('*')) {
        out.push(el);
        if (el.shadowRoot) walk(el.shadowRoot);
      }
    };
    walk(root);
    return out;
  };
  const labelOf = (e) => {
    let t = e.getAttribute('aria-label') || '';
    if (!t && e.labels && e.labels[0]) t = e.labels[0].innerText;
    const lb = e.getAttribute('aria-labelledby');
    if (!t && lb) {
      const r = e.getRootNode();
      t = lb.split(' ').map(i => ((r.getElementById ? r.getElementById(i) : null) || document.getElementById(i) || {}).innerText || '').join(' ');
    }
    if (!t && e.id) {
      const r = e.getRootNode();
      const l = r.querySelector ? r.querySelector('label[for="' + e.id + '"]') : null;
      if (l) t = l.innerText;
    }
    return (t || e.placeholder || e.name || '').replace(/\s+/g, ' ').trim();
  };
  const visible = (e) => { const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0; };
  const fields = () => all().filter(e => /^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName) && e.type !== 'hidden' && visible(e))
    .map((e, i) => ({ i, tag: e.tagName, type: e.type, label: labelOf(e).slice(0, 90), req: !!(e.required || e.getAttribute('aria-required') === 'true'),
      val: e.type === 'checkbox' || e.type === 'radio' ? e.checked : (e.value || '').slice(0, 60),
      opts: e.tagName === 'SELECT' ? [...e.options].map(o => o.text.trim()).slice(0, 15) : undefined }));
  const field = (i) => all().filter(e => /^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName) && e.type !== 'hidden' && visible(e))[i];
  const buttons = () => all().filter(e => (e.tagName === 'BUTTON' || e.getAttribute('role') === 'button') && visible(e))
    .map((e, i) => ({ i, text: (e.innerText || e.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 60) }));
  const button = (i) => all().filter(e => (e.tagName === 'BUTTON' || e.getAttribute('role') === 'button') && visible(e))[i];
  const setValue = (i, v) => {
    const e = field(i); if (!e) return 'missing';
    const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : e.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(e, v);
    e.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
    e.dispatchEvent(new Event('change', { bubbles: true, composed: true }));
    e.dispatchEvent(new Event('blur', { bubbles: true, composed: true }));
    return e.value;
  };
  const focusSelect = (i) => { const e = field(i); if (!e) return false; e.scrollIntoView({ block: 'center' }); e.focus(); if (e.select) e.select(); return e.getRootNode().activeElement === e || document.activeElement === e; };
  const text = () => all().filter(e => e.shadowRoot).map(e => e.shadowRoot.textContent).join(' ').replace(/\s+/g, ' ').slice(0, 3000);
  return { all, fields, field, buttons, button, setValue, focusSelect, labelOf, text };
})();
'ok';
