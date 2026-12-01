(() => { const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  return [...document.querySelectorAll('input, select, textarea, button')].filter(e => vis(e) && e.type !== 'hidden').map((e, i) => {
    if (!e.dataset.ff) e.dataset.ff = 'f' + Math.random().toString(36).slice(2, 7);
    let l = e.id ? document.querySelector('label[for="' + e.id + '"]') : null;
    let lab = (l ? l.innerText : (e.getAttribute('aria-label') || e.placeholder || e.name || '')).replace(/\s+/g, ' ').trim().slice(0, 50);
    let v = e.tagName === 'SELECT' ? (e.selectedOptions[0] || {}).text : (e.type === 'checkbox' || e.type === 'radio') ? String(e.checked) : (e.tagName === 'BUTTON' ? e.innerText.trim().slice(0, 30) : e.value);
    return [e.dataset.ff, e.tagName.toLowerCase() + (e.type ? ':' + e.type : ''), e.name || '', lab, String(v || '').slice(0, 60)]; }); })()
