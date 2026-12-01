import subprocess, sys, json, time, os
D = os.path.dirname(os.path.abspath(__file__))
def ff(*a):
    a = list(a) + (['--tab', os.environ['FF_TAB']] if os.environ.get('FF_TAB') and a and a[0] == 'js' else [])  # FF_TAB=2: target tab
    r = subprocess.run([sys.executable, os.path.join(D, '..', 'ff.py'), *a], capture_output=True, text=True, encoding='utf-8', timeout=60)
    return (r.stdout or r.stderr).strip()
def edit(i):
    return ff('js', f"(() => {{ const b = [...document.querySelectorAll('a, button')].filter(e => /^EDITAR$/i.test(e.innerText.trim()))[{i}]; b.scrollIntoView({{block:'center'}}); b.click(); return 'clicked'; }})()")
def fields():
    return json.loads(ff('js', open(os.path.join(D, 'fields.js'), encoding='utf-8').read()))
def setv(ffid, val):
    v = json.dumps(val)
    return ff('js', f"""(() => {{ const e = document.querySelector('[data-ff="{ffid}"]'); if (!e) return 'no el';
      if (e.tagName === 'SELECT') {{ const o = [...e.options].find(o => o.text.trim() === {v} || o.value === {v}) || [...e.options].find(o => o.text.toLowerCase().includes(String({v}).toLowerCase()));
        if (!o) return 'no option'; e.value = o.value; }}
      else if (e.type === 'checkbox' || e.type === 'radio') {{ if (e.checked !== {v}) e.click(); return String(e.checked); }}
      else {{ const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
        Object.getOwnPropertyDescriptor(proto, 'value').set.call(e, {v}); }}
      e.dispatchEvent(new Event('input', {{bubbles:true}})); e.dispatchEvent(new Event('change', {{bubbles:true}})); e.dispatchEvent(new Event('blur', {{bubbles:true}}));
      return (e.tagName === 'SELECT' ? e.selectedOptions[0].text : e.value).slice(0, 50); }})()""")
def click(ffid):
    return ff('js', f"(() => {{ const e = document.querySelector('[data-ff=\"{ffid}\"]'); e.click(); return 'clicked'; }})()")
def show(filter_names=None):
    for f in fields():
        if f[1].startswith('button') and f[4] in ('', 'EDITAR'):
            continue
        print(f)
if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'edit': print(edit(int(sys.argv[2]))); time.sleep(2.5); show()
    elif cmd == 'show': show()
    elif cmd == 'set':
        for pair in json.loads(sys.argv[2]): print(pair[0], '->', setv(pair[0], pair[1]))
    elif cmd == 'click': print(click(sys.argv[2]))
