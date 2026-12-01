# Candidate profile loader: config/profile.json + config/experiences.json -> P (read by rules.py and the adapters).
# Nothing personal lives in code. The CPF is never stored: pass it at run time in the AP_CPF environment variable.
# AP_PROFILE / AP_EXPERIENCES may point to other files (the offline tests use the .example files).
import json
import os
import re
import unicodedata

PIPE = os.environ.get("AP_PIPE") or os.getcwd()
KIT = os.path.dirname(PIPE)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    s = s.replace("*", " ")
    return re.sub(r"\s+", " ", s).strip()


def _load(env, name):
    path = os.environ.get(env) or os.path.join(KIT, "config", name)
    if not os.path.exists(path):
        raise SystemExit(f"missing {path}: copy config/{name.replace('.json', '.example.json')} to config/{name} and fill it in")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _abs(p):
    return p if not p or os.path.isabs(p) else os.path.join(KIT, p)


P = _load("AP_PROFILE", "profile.json")
_X = _load("AP_EXPERIENCES", "experiences.json")
P.pop("_help", None)

P.setdefault("full", f"{P['first']} {P['last']}")
P.setdefault("phone_digits", re.sub(r"\D", "", P["phone_intl"])[-11:])  # Brazil: DDD + number, no +55
if P.get("birth") and not P.get("birth_iso"):
    d, m, y = P["birth"].split("/")
    P["birth_iso"] = f"{y}-{m}-{d}"
P.setdefault("address_full", f"{P['street']}, {P['number']}" + (f", {P['complement']}" if P.get("complement") else "")
             + f", {P['district']}, {P['city']} - {P['uf']}, {P['cep']}")
P["cpf"] = os.environ.get("AP_CPF", "").strip()
P["resume"] = {k: _abs(v) for k, v in P["resume"].items()}
P["resume_recruiting"] = {k: _abs(v) for k, v in (P.get("resume_alt") or P["resume"]).items()}
P["exp"] = {"pt": _X["pt"], "en": _X["en"]}
P.setdefault("github", P.get("portfolio", ""))
P.setdefault("years_default", 3)
P.setdefault("pronoun_choose", [])
P.setdefault("relocate", False)
P.setdefault("onsite_no_regex", r"sao paulo|\bsp\b|curitiba|belo horizonte|porto alegre|campinas|brasilia")
P.setdefault("city_regex", norm(P["city"]))
P.setdefault("strong_skills_regex", r"python|automa|\bia\b|\bai\b|dados|data|excel|\bbi\b")
P.setdefault("languages", {"portuguese": "native"})
P.setdefault("education", [])
P.setdefault("gov", None)
P.setdefault("location_text", {"pt": f"{P['district']}, {P['city']} ({P['uf']}), Brasil", "en": f"{P['city']}, {P['uf']}, Brazil"})


def salary_amount(ctx, text):
    """Salary figure for a field. USD: the candidate's monthly minimum (x12 per year, /176 per hour).
    BRL: CLT figure for CLT roles, PJ figure for contractor or unknown contracts."""
    s = text.lower()
    sal = P["salary"]
    usd = re.search(r"usd|us\$|dolar|dollar|\$ ?us", s) or ctx.get("currency") == "usd"
    annual = re.search(r"year|annual|anual|por ano|\bano\b|yearly", s)
    hourly = re.search(r"hour|hora", s)
    if usd:
        m = sal["usd_month"]
        return m * 12 if annual else (round(m / 176, 1) if hourly else m)
    base = sal["clt"] if ctx.get("contract") == "clt" else sal["pj"]
    return base * 12 if annual else (round(base / 176) if hourly else base)
