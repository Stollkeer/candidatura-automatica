// Field scanner for the auto-apply engine. Needs window.__deep (deep.js) loaded first.
// Returns every visible form field (radios/checkbox groups merged) with a stable data-apid handle.
(() => {
  window.__apn = window.__apn || 0;
  const vis = e => { if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const txt = e => ((e && (e.innerText || e.textContent)) || '').trim();
  const lines = s => (s || '').split('\n').map(x => x.trim()).filter(Boolean);
  const first = s => lines(s)[0] || '';
  const labOf = e => (e.labels && e.labels[0]) || e.closest('label') ||
    (e.id && e.getRootNode().querySelector ? e.getRootNode().querySelector('label[for="' + CSS.escape(e.id) + '"]') : null);
  const optLabel = e => {
    const l = labOf(e); let t = l ? txt(l) : '';
    if (!t && e.nextElementSibling) t = txt(e.nextElementSibling);
    for (let c = e.parentElement, k = 0; !t && c && k < 3; k++, c = c.parentElement) { const x = txt(c); if (x && x.length < 80) t = x; }
    return first(t) || e.value || '';
  };
  const label = e => {
    const lo = labOf(e); if (lo && txt(lo)) return first(txt(lo));
    const al = e.getAttribute('aria-label'); if (al && al.trim()) return al.trim();
    const lb = e.getAttribute('aria-labelledby');
    if (lb) { const t = lb.split(' ').map(id => txt(document.getElementById(id))).join(' ').trim(); if (t) return first(t); }
    let p = e;
    for (let k = 0; k < 6 && p; k++) { p = p.parentElement; const t = first(txt(p)); if (t && t.length > 1) return t; }
    return e.placeholder || e.name || '';
  };
  const groupLabel = (els, opts) => {
    const al = els[0].getAttribute('aria-label') || '';  // LinkedIn puts the question in each radio's aria-label
    if (al.length > 15 && els.every(x => x.getAttribute('aria-label') === al)) return al.trim();
    let a = els[0].parentElement;
    while (a && !els.every(x => a.contains(x))) a = a.parentElement;
    for (let k = 0; k < 7 && a; k++, a = a.parentElement) {
      const ls = lines(txt(a));
      const i = ls.findIndex(l => opts.includes(l));
      const before = (i < 0 ? ls : ls.slice(0, i)).filter(l => l.length > 2 && !/^limpar|^clear/i.test(l));
      if (before.length) return before[before.length - 1];
    }
    return '';
  };
  // a visible modal with form fields (LinkedIn Easy Apply, cookie-free dialogs) is the only scope that matters
  // shadow-aware; must be a real modal (tall), not a search dropdown that also has role=dialog
  const dlg = window.__deep.all().filter(d => (d.getAttribute('role') === 'dialog' || d.tagName === 'DIALOG' || /artdeco-modal|easy-apply-modal/.test(String(d.className)))
    && d.getBoundingClientRect().height > 200 && d.querySelector('input, textarea, select')).pop();
  const all = window.__deep.all().filter(e => (!dlg || dlg.contains(e)) && /^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName) &&
    !/^(hidden|submit|button|image|reset)$/.test(e.type));
  const out = []; const groups = {}; const order = [];
  for (const e of all) {
    const rc = e.type === 'radio' || e.type === 'checkbox';
    const shown = vis(e) || (rc && (vis(labOf(e)) || vis(e.parentElement)));
    if (!shown && e.type !== 'file') continue;
    if (!e.dataset.apid) e.dataset.apid = 'ap' + (++window.__apn);
    const req = !!(e.required || e.getAttribute('aria-required') === 'true');
    const multiCheck = e.type === 'checkbox' && e.name && all.filter(x => x.type === 'checkbox' && x.name === e.name).length > 1;
    if (e.type === 'radio' || multiCheck) {
      const key = e.type + ':' + (e.name || e.dataset.apid);
      if (!groups[key]) { groups[key] = []; order.push(key); out.push({ group: key }); }
      groups[key].push(e); continue;
    }
    let kind = e.tagName === 'SELECT' ? 'select' : e.tagName === 'TEXTAREA' ? 'textarea' : e.type;
    const ph = e.placeholder || '';
    if (kind === 'text' && (e.getAttribute('role') === 'combobox' || e.getAttribute('aria-autocomplete') ||
        e.getAttribute('aria-haspopup') || /escolha|selecione|^select|choose/i.test(ph))) kind = 'combo';
    const f = { id: e.dataset.apid, kind, label: kind === 'checkbox' ? optLabel(e) : label(e), ph, req };
    if (kind === 'select') { f.opts = [...e.options].map(o => o.text.trim()); f.value = e.selectedIndex >= 0 ? e.options[e.selectedIndex].text.trim() : ''; }
    else if (kind === 'checkbox') f.value = e.checked;
    else if (kind === 'combo') {  // react-select keeps the choice in a sibling element, not in the input
      const c = e.closest('[class*=control]');
      const sv = c ? [...c.querySelectorAll('[class*=single-value], [class*=multi-value__label]')].map(x => txt(x)).join(' | ') : '';
      f.value = sv || e.value || '';
    }
    else f.value = e.value || '';
    out.push(f);
  }
  for (let i = 0; i < out.length; i++) {
    if (!out[i].group) continue;
    const els = groups[out[i].group]; const opts = els.map(optLabel);
    out[i] = { id: els[0].dataset.apid, ids: els.map(x => x.dataset.apid), kind: els[0].type === 'radio' ? 'radio' : 'checkgroup',
      label: groupLabel(els, opts), opts, value: els.filter(x => x.checked).map(optLabel).join(' | '),
      req: els.some(x => x.required || x.getAttribute('aria-required') === 'true') };
  }
  return out;
})()
