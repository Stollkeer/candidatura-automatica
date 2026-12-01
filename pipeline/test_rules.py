# Offline check of the answer rules (no browser). Runs against config/profile.example.json + experiences.example.json,
# so it passes on a fresh install. After filling config/, run `python test_rules.py --real` to sanity-check the real
# profile (prints every answer; no assertions). Add a case here whenever a form trap is fixed in rules.py.
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
os.environ["AP_PIPE"] = HERE
REAL = "--real" in sys.argv
if not REAL:
    os.environ["AP_PROFILE"] = os.path.join(KIT, "config", "profile.example.json")
    os.environ["AP_EXPERIENCES"] = os.path.join(KIT, "config", "experiences.example.json")
os.environ.pop("AP_CPF", None)

g = {}
exec(open(os.path.join(HERE, "profile.py"), encoding="utf-8").read(), g)
exec(open(os.path.join(HERE, "rules.py"), encoding="utf-8").read(), g)
YN = ["Sim", "Não"]

CASES = [  # (label, kind, opts, other labels on the page, expected regex on the chosen option / text, or UNKNOWN)
    ("Nome completo", "text", None, [], r"^Maria Exemplo da Silva$"),
    ("Nome", "text", None, ["sobrenome"], r"^Maria$"),
    ("E-mail", "text", None, [], r"maria\.exemplo@gmail\.com"),
    ("Celular com DDD", "tel", None, [], r"^21999990000$"),
    ("Mobile phone", "tel", None, [], r"^21999990000$"),  # PT form: digits only (masks break on +55)
    ("CEP", "text", None, [], r"^20000-000$"),
    ("Cidade", "text", None, [], r"^Rio de Janeiro$"),
    ("Estado", "text", None, [], r"^Rio de Janeiro$"),
    ("CPF", "text", None, [], r"^UNKNOWN$"),  # never invented; comes from AP_CPF
    ("Pretensão salarial (CLT)", "text", None, [], r"^\d+$"),
    ("1. Qual é sua última remuneração e pretensão salarial?", "textarea", [], [], r"4\.000.*negoci"),
    ("Você tem disponibilidade para início imediato?", "radio", YN, [], r"^Sim$"),
    ("Possui inglês fluente?", "radio", YN, [], r"^Não$"),          # profile english b2 + 'fluente' in the question
    ("Você fala inglês?", "radio", YN, [], r"^Sim$"),               # b2 without 'fluent' -> yes
    ("Nível de inglês", "select", ["Básico", "Intermediário", "Avançado", "Fluente"], [], r"^Intermedi"),
    ("Possui graduação completa?", "radio", YN, [], r"^Sim$"),
    ("Possui mestrado?", "radio", YN, [], r"^Não$"),
    ("Graduação em Engenharia ou Computação?", "radio", YN, [], r"^Não$"),
    ("Escolaridade", "select", ["Ensino médio completo", "Superior incompleto", "Superior completo", "Pós-graduação"], [], r"^Superior completo$"),
    ("Tem disponibilidade para mudar de cidade?", "radio", YN, [], r"^Não$"),
    ("Você possui CNH?", "radio", YN, [], r"^Não$"),
    ("Você já trabalhou em órgão público?", "radio", YN, [], r"^Não$"),
    ("Você tem experiência com compras de materiais indiretos?", "radio", YN, [], r"^Sim$"),   # strong_skills_regex
    ("Você tem experiência com Kubernetes?", "radio", YN, [], r"^UNKNOWN$"),                  # not a listed strength -> ask
    ("Gostaria de receber nossa newsletter?", "checkbox", None, [], r"^False$"),
    ("Li e aceito a política de privacidade", "checkbox", None, [], r"^True$"),
]


def answer(label, kind, opts, labels):
    f = {"label": label, "kind": kind, "opts": opts or [], "value": "", "ph": ""}
    ctx = {"lang": "pt", "contract": "clt", "labels": [g["norm"](x) for x in labels + [label]]}
    spec = g["resolve"](f, ctx, {})
    if not spec or spec.get("unknown"):
        return "UNKNOWN"
    if "tick" in spec:
        return str(spec["tick"])
    if kind in ("select", "combo", "radio") and spec.get("choose"):
        for rx in spec["choose"]:
            for o in opts:
                if re.search(rx, g["norm"](o)):
                    return o
        return "NOMATCH " + str(spec["choose"])
    return spec.get("text", "NOTEXT")


if REAL:
    for label, kind, opts, labels, _ in CASES:
        print(f"{label[:60]:60} -> {answer(label, kind, opts, labels)}")
    sys.exit(0)

bad = 0
for label, kind, opts, labels, want in CASES:
    got = answer(label, kind, opts, labels)
    if not re.search(want, str(got)):
        bad += 1
        print(f"FAIL {label!r}: got {got!r}, want /{want}/")
print(f"{len(CASES) - bad}/{len(CASES)} passed")
sys.exit(1 if bad else 0)
