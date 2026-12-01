# Offline unit tests for the browser-free helpers of engine.py, adapters/inhire.py and ffgmail.py (2026-11-19).
# Run: PYTHONUTF8=1 python test_helpers.py   (the 55 rule tests live in test_rules.py)
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["AP_PIPE"] = HERE
if not os.path.exists(os.path.join(os.path.dirname(HERE), "config", "profile.json")):  # fresh install: examples
    os.environ.setdefault("AP_PROFILE", os.path.join(os.path.dirname(HERE), "config", "profile.example.json"))
    os.environ.setdefault("AP_EXPERIENCES", os.path.join(os.path.dirname(HERE), "config", "experiences.example.json"))
g = {"__name__": "engine_offline"}
exec(open(os.path.join(HERE, "engine.py"), encoding="utf-8").read(), g)
exec(open(os.path.join(HERE, "adapters", "inhire.py"), encoding="utf-8").read(), g)
import ffgmail

bad, total = 0, 0


def check(name, got, want):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print("FAIL", name, "->", repr(got), "| expected", repr(want))


# cookie banners: reject-type only, never accept
pick = g["cookie_btn_pick"]
check("cookie reject pt", pick(["Aceitar todos", "Rejeitar todos"]), 1)
check("cookie rejeitar", pick(["Personalizar", "Rejeitar"]), 1)
check("cookie recusar", pick(["Recusar", "Aceitar"]), 0)
check("cookie reject all", pick(["Accept All Cookies", "Reject All"]), 1)
check("cookie decline", pick(["Decline", "Accept"]), 0)
check("cookie only necessary", pick(["Allow all", "Only necessary"]), 1)
check("cookie rechazar", pick(["Aceptar todo", "Rechazar todo"]), 1)
check("cookie solo necesarias", pick(["Aceptar", "Solo necesarias"]), 1)
check("cookie confirm choices fallback", pick(["Accept all", "Confirm My Choices"]), 1)
check("cookie reject beats confirm", pick(["Confirm My Choices", "Reject All"]), 1)
check("cookie accept only -> none", pick(["Accept all", "Aceitar tudo", "I agree"]), None)
check("cookie unrelated -> none", pick(["Apply now", "Sign in"]), None)
check("cookie rejeitar cookies", pick(["Rejeitar cookies"]), 0)

# submit button texts
sub = g["is_submit_text"]
for t in ["SEND INFORMATION", "Enviar a minha candidatura", "Apply", "Submit application", "Concluir", "Finalizar", "Enviar candidatura",
          "Candidatar-se", "Confirmar candidatura", "Submit"]:
    check("submit yes " + t, sub(t), True)
for t in ["Cancel", "Voltar", "Back", "Next", "Avançar", "", "Salvar rascunho"]:
    check("submit no " + repr(t), sub(t), False)
check("submit multi-line takes first line", sub("Concluir\nSegunda linha"), True)

# upload: DOM walk through iframes / shadow roots
tree = {"nodeName": "#document", "children": [
    {"nodeName": "HTML", "children": [{"nodeName": "INPUT", "backendNodeId": 5, "attributes": ["type", "text", "name", "email"]},
                                      {"nodeName": "IFRAME", "contentDocument": {"nodeName": "#document", "children": [
                                          {"nodeName": "INPUT", "backendNodeId": 9, "attributes": ["type", "file", "name", "cv"]}]}},
                                      {"nodeName": "DIV", "shadowRoots": [{"nodeName": "#document-fragment", "children": [
                                          {"nodeName": "INPUT", "backendNodeId": 11, "attributes": ["type", "FILE", "id", "attachment"]}]}]}]}]}
ins = g["walk_file_inputs"](tree)
check("walk finds 2 file inputs", [i["backendNodeId"] for i in ins], [9, 11])
check("pick by name", g["pick_file_input"](ins, "cv")["backendNodeId"], 9)
check("pick by id", g["pick_file_input"](ins, "attach")["backendNodeId"], 11)
check("pick falls back to first", g["pick_file_input"](ins, "zzz")["backendNodeId"], 9)
check("pick bad regex falls back", g["pick_file_input"](ins, "+")["backendNodeId"], 9)
check("pick none", g["pick_file_input"]([], "cv"), None)
check("upload paths", sorted(g["UPLOAD_PATHS"]), ["en", "pt"])

# himalayas closed listings
for t in ["This job is no longer available", "This position has been filled", "Job expired", "Page not found"]:
    check("closed " + t, g["closed_listing"](t), True)
check("open listing", g["closed_listing"]("Senior engineer. Apply now. Remote worldwide"), False)

# inhire option matching (accent-insensitive, via norm())
om = g["ih_opt_match"]
check("ih Brasil (BR)", om(["Argentina (AR)", "Brasil (BR)"], r"^brasil"), "Brasil (BR)")
check("ih city", om(["Rio de Janeiro - RJ", "Niterói - RJ"], r"rio de janeiro - rj"), "Rio de Janeiro - RJ")
check("ih phone", om(["Argentina +54", "Brasil +55"], r"brasil|\+55"), "Brasil +55")
check("ih prefer not", om(["Mulher", "Homem", "Prefiro não responder"], r"^prefiro nao"), "Prefiro não responder")
check("ih pcd Não", om(["Sim", "Não"], r"^nao$"), "Não")
check("ih language", om(["English", "Português [BR]", "Español"], r"portugu"), "Português [BR]")
rx = {q: w for q, w in g["IH_DIVERSITY"]}
check("ih diversity count", len(rx), 4)
check("ih consent label", bool(re.search(g["IH_CONSENT_RX"], g["norm"]("Li e concordo com a Política de Privacidade"))), True)
check("ih next btn", [bool(re.search(g["IH_NEXT_RX"], g["norm"](t))) for t in ("Avançar", "Próximo", "Voltar", "Cancelar")], [True, True, False, False])

# gmail helpers
ls = ["https://a.com/x?token=1", "https://mail.google.com/mail/u/0", "https://a.com/x?token=1", "https://b.com/reset?pwd=2",
      "https://x.com/unsubscribe", "mailto:a@b.c", "https://b.com/other"]
check("links dedupe+junk", ffgmail.filter_links(ls), ["https://a.com/x?token=1", "https://b.com/reset?pwd=2", "https://b.com/other"])
check("links match", ffgmail.filter_links(ls, r"pwd|token"), ["https://a.com/x?token=1", "https://b.com/reset?pwd=2"])
check("row format", ffgmail.fmt_row({"from": "Subsea7", "subj": "Password reset", "date": "18 de nov. de 2026"}), "18 de nov. de 2026 | Subsea7 | Password reset")

print(f"{total - bad}/{total} ok")
sys.exit(1 if bad else 0)
