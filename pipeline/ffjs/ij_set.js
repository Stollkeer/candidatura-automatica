(() => {
  // __ARGS__ = {prefix, fields: {idSuffix: value | true/false}, click: idSuffixOrId}
  const A = __ARGS__, out = [];
  const get = k => document.getElementById(A.prefix + k) || document.getElementById(k);
  for (const [k, v] of Object.entries(A.fields || {})) {
    const e = get(k);
    if (!e) { out.push(k + ': NO EL'); continue; }
    if (e.type === 'checkbox') { if (e.checked !== v) e.click(); out.push(k + '=' + e.checked); continue; }
    if (e.tagName === 'SELECT') {
      const o = [...e.options].find(o => o.text.trim() === v) || [...e.options].find(o => o.text.includes(v));
      if (!o) { out.push(k + ': no option ' + v); continue; }
      e.value = o.value;
    } else {
      const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, 'value').set.call(e, v);
    }
    ['input', 'change', 'blur'].forEach(t => e.dispatchEvent(new Event(t, {bubbles: true})));
    out.push(k + '=' + String(e.tagName === 'SELECT' ? e.selectedOptions[0].text : e.value).slice(0, 40) + (e.maxLength > 0 ? ' (max ' + e.maxLength + ')' : ''));
  }
  if (A.click) { get(A.click).click(); out.push('clicked ' + A.click); }
  return out.join(' | ');
})()
