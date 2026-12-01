# exec'd in browser-harness with JOB_ID set: opens the LinkedIn job and reports title, apply route, status and description.
import time
import urllib.parse

goto_url(f"https://www.linkedin.com/jobs/view/{JOB_ID}/")
wait_for_load()
time.sleep(5)
print("TITLE:", js("document.title"))
acts = js("""(() => [...document.querySelectorAll('a, button')].filter(b => b.offsetParent && /Candidat/.test((b.innerText||'') + (b.getAttribute('aria-label')||'')) && !(b.getAttribute('href')||'').includes('search-results')).map(b => [b.tagName, (b.innerText||'').trim().slice(0,30), (b.getAttribute('href')||'')]))()""")
for a in acts[:2]:
    ext = urllib.parse.parse_qs(urllib.parse.urlparse(a[2]).query).get("url", [a[2]])[0] if a[2] else ""
    print("APPLY:", a[1], ext[:180])
t = js("document.body.innerText")
for k in ("Candidatura enviada", "Não aceita mais candidaturas", "Candidatou-se"):
    if k in t:
        print("STATUS:", k)
i = t.find("Sobre a vaga")
print(t[i:i + DESC_CHARS] if i >= 0 else "no description")
