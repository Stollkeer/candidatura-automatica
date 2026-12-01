# Answer rules for the auto-apply engine. Exec'd after profile.py (needs P, norm, salary_amount).
# A rule matches on the normalized question label (q), the joined options (opts) and the field kind.
# It returns a spec: {"text": str} for text fields, {"choose": [regex...], "typed": str} for choice fields,
# {"tick": bool} for single checkboxes, {"unknown": True} to force the question to the review list.
import json
import os
import re

CACHE_PATH = os.path.join(PIPE, "answers_cache.json")
YES, NO = [r"^(yes|sim)\b"], [r"^(no|nao)\b"]
CHOICE = ("select", "combo", "radio")


def R(q=None, opts=None, kinds=None, fn=None, **spec):
    return dict(q=q, opts=opts, kinds=kinds, fn=fn, spec=spec)


def yn(f):
    o = [norm(x) for x in f.get("opts") or []]
    return any(re.match(r"(yes|sim)\b", x) for x in o) and any(re.match(r"(no|nao)\b", x) for x in o)


def L(ctx, pt, en):
    return pt if ctx["lang"] == "pt" else en


def _band(f, amount):
    """Pick the option whose numeric range contains amount (salary or years bands)."""
    for o in f.get("opts") or []:
        nums = [float(n.replace(".", "").replace(",", ".")) for n in re.findall(r"\d[\d.,]*", o)]
        nums = [n * 1000 if re.search(r"\d\s*k\b", o.lower()) and n < 1000 else n for n in nums]
        if len(nums) >= 2 and nums[0] <= amount <= nums[1]:
            return {"choose": ["^" + re.escape(norm(o)) + "$"]}
        if len(nums) == 1 and re.search(r"\+|acima|mais de|more than|above|over", o.lower()) and amount >= nums[0]:
            return {"choose": ["^" + re.escape(norm(o)) + "$"]}
    return None


def _near_band(f, amount):
    """No band holds the figure: the lowest band that starts above it (user 2026-11-24: adapt, never below the figure)."""
    best = None
    for o in f.get("opts") or []:
        nums = [float(n.replace(".", "").replace(",", ".")) for n in re.findall(r"\d[\d.]*(?:,\d{2})?", o)]
        if nums and nums[0] > amount and not re.search(r"^(ate|up to|less|menos|abaixo|below|under)", norm(o)) and (best is None or nums[0] < best[0]):
            best = (nums[0], o)
    return {"choose": ["^" + re.escape(norm(best[1])) + "$"]} if best else None


def _salary(f, ctx):
    amt = salary_amount(ctx, f["label"] + " " + " ".join(f.get("opts") or []))
    if f["kind"] in CHOICE:
        return _band(f, amt) or _near_band(f, amt)
    return {"text": str(amt), "salary": amt}


def _years(f, ctx):
    return _band(f, P["years_default"]) if f["kind"] in CHOICE else {"text": str(P["years_default"])}


def _level(f, ctx):
    core = re.search(P["strong_skills_regex"], norm(f["label"]))
    if yn(f):  # yes/no "do you have experience with X": yes only for the candidate's listed strengths, else ask
        return {"choose": YES} if core else {"unknown": True}
    # descriptive scales (InHire quizzes): "Nunca utilizei" / "Já utilizei com apoio" / "Consigo aplicar de forma autônoma"
    top, mid = [r"avancad|advanced|expert|especialista", r"autonom"], [r"intermedi", r"com apoio|tarefas simples"]
    return {"choose": (top + mid) if core else (mid + top)}


def _name(f, ctx):
    has_last = any(re.search(r"sobrenome|last name|surname", x) for x in ctx["labels"])
    return {"text": P["first"] if has_last else P["full"]}


def _onsite(f, ctx):
    if re.search(P["onsite_no_regex"], norm(f["label"])):
        return {"choose": NO}
    return {"choose": YES}


def _phone(f, ctx):
    # Brazilian forms mask "(DD) NNNNN-NNNN": typing "+55..." shifts the digits (TOTVS 2026-11-17). Keep the
    # international form only where the field already holds a "+" country prefix or the form is in English.
    br = ctx.get("lang") == "pt" and not str(f.get("value") or "").startswith("+")
    return {"text": P["phone_digits"] if br or "(" in f.get("ph", "") or "ddd" in norm(f["label"]) else P["phone_intl"]}


def _address(f, ctx):
    split = any(re.search(r"^numero|^number|^n[o.]?$", x) for x in ctx["labels"])
    if split:
        return {"text": P["street"]}
    if any(re.search(r"complemento|bairro|district|neighbo", x) for x in ctx["labels"]):  # street + number only
        return {"text": P["street"] + ", " + P["number"]}
    return {"text": P["address_full"]}


def _brl(n, sep="."):
    return f"{n:,.0f}".replace(",", sep)


_LEVELS = {  # profile "languages": {"english": "c1", ...}; levels: native, c2, c1, b2, b1, a2, a1, none
    "native": ([r"nativ|native", r"fluen", r"\bc2\b"], "Nativo", "Native"),
    "c2": ([r"fluen", r"\bc2\b", r"nativ|native", r"avancad|advanced"], "Fluente (C2)", "Fluent (C2)"),
    "c1": ([r"avancad|advanced", r"\bc1\b", r"fluen"], "Avançado (C1)", "Advanced (C1)"),
    "b2": ([r"intermedi", r"\bb2\b", r"avancad|advanced"], "Intermediário (B2)", "Upper-intermediate (B2)"),
    "b1": ([r"intermedi", r"\bb1\b", r"basic|basico"], "Intermediário (B1)", "Intermediate (B1)"),
    "a2": ([r"basic|basico", r"\ba2\b", r"elementar|elementary"], "Básico (A2)", "Basic (A2)"),
    "a1": ([r"basic|basico", r"\ba1\b", r"iniciante|beginner"], "Básico (A1)", "Beginner (A1)"),
    "none": ([r"nenhum|none|nao (falo|possuo|tenho)|^no$|^nao$"], "Não falo", "None"),
}


def _lang(f, c, key):
    lv = str(P["languages"].get(key, "none")).lower()
    regs, pt, en = _LEVELS.get(lv, _LEVELS["none"])
    if yn(f):
        strong = lv in ("native", "c2", "c1")
        asks_fluent = re.search(r"fluen|avancad|advanced|proficien", norm(f["label"]))
        return {"choose": YES if strong or (lv in ("b2", "b1") and not asks_fluent) else NO}
    return {"choose": regs, "text": L(c, pt, en)}


def _has_degree(levels):
    return any(d.get("level") in levels and d.get("status") == "finished" for d in P["education"])


def _degree_matches(f):
    nl = norm(f["label"])
    return any(d.get("status") == "finished" and d.get("field_regex") and re.search(d["field_regex"], nl) for d in P["education"])


def _schooling():
    out = []
    for d in P["education"]:
        lv, st = d.get("level"), d.get("status")
        if lv in ("master", "phd", "mba", "postgrad") and st == "in_progress":
            out.append(r"mestrado.*(cursando|incomplet|andamento)|pos.?gradua.*(cursando|incomplet|andamento)|master.*(progress|incomplete)")
        elif lv in ("master", "phd") and st == "finished":
            out.append(r"mestrado completo|master|doutorado|phd")
        elif lv == "postgrad" and st == "finished":
            out.append(r"pos.?gradua.*complet|especializa|postgrad")
    if _has_degree(("bachelor",)):
        out.append(r"superior completo|bachelor|graduacao completa|bacharel|ensino superior")
    elif any(d.get("level") == "bachelor" for d in P["education"]):
        out.append(r"superior (incompleto|cursando)|graduacao (incompleta|em andamento|cursando)|undergraduate")
    return out or [r"medio completo|high school|ensino medio"]


RULES = [
    # single checkboxes: consents yes, marketing / disagree / special statuses no
    R(r"nao concordo|do not agree|discordo|nao aceito", kinds=("checkbox",), tick=False),
    R(r"newsletter|marketing|novidades|promoc|ofertas|receber (comunica|mensagens|e-?mails|noticias)|whatsapp|sms",
      kinds=("checkbox",), tick=False),
    R(r"nao sou brasileiro|deficien|disabilit|\bpcd\b|^s/n$|trabalho aqui atualmente|currently work", kinds=("checkbox",), tick=False),
    R(r"concordo|aceito|agree|accept|li e |i have read|privacidade|privacy|termo|terms|consent|declaro|confirm|certify|lgpd|gdpr|autorizo",
      kinds=("checkbox",), tick=True),
    # identity and contact
    R(r"\bcpf\b|^000\.000\.000-00$", fn=lambda f, c: {"text": P["cpf"]} if P["cpf"] else {"unknown": True}),
    R(r"sobrenome|last name|surname|family name", text=P["last"]),
    R(r"primeiro nome|first name|given name", text=P["first"]),
    # long questions that merely contain "nome completo da empresa" (V.tal compliance, 2026-11-17) are not the name field
    R(r"nome completo|full name|seu nome completo|nome e sobrenome", fn=lambda f, c: {"text": P["full"]} if len(norm(f["label"])) < 60 else None),
    R(r"^name$|^nome$|your name|seu nome", fn=_name),
    R(r"e-?mail.*(indicou|referr)|(indicou|referred you).*e-?mail|qual o seu tipo de deficiencia|type of disability", unknown=True),  # stays empty
    R(r"e-?mail", fn=lambda f, c: {"choose": [r"@"]} if f["kind"] in CHOICE else {"text": P["email"]}),  # LinkedIn: account e-mail dropdown
    R(r"celular|telefone|phone|whatsapp|mobile|\bfone\b|contato", fn=_phone),
    R(r"linkedin", text=P["linkedin"]),
    R(r"github|portfolio|website|site pessoal|personal site|\burl\b", text=P["github"]),
    R(r"nascimento|birth|data de nasc", fn=lambda f, c: {"text": P["birth_iso"] if f["kind"] == "date" else P["birth"]}),
    R(r"\bcep\b|zip|postal", text=P["cep"]),
    R(r"estado civil|marital", unknown=True),
    R(r"^numero$|^number$|^n[o.]?$|street number", text=P["number"]),
    R(r"complemento|apartment|\bapt\b|suite", text=P["complement"]),
    R(r"bairro|neighbou?rhood|district", text=P["district"]),
    R(r"endereco|address|logradouro|^rua\b|street", fn=_address),
    R(r"nacionalidade|nationality|citizenship|cidadania", choose=[r"brasileir|brazilian", r"^brasil|^brazil"], text="Brasileira"),
    R(r"\bpais\b|country", choose=[r"^brasil|^brazil"], typed="Bra", fn=lambda f, c: {"text": L(c, "Brasil", "Brazil"),
                                                                                       "choose": [r"^brasil|^brazil"], "typed": "Bra"}),
    R(r"cidade|city|municipio", fn=lambda f, c: None if re.search(r"reloc|mudar|mudanca|willing to move", norm(f["label"])) else {"text": P["city"], "choose": ["^" + norm(P["city"])], "typed": P["city"][:6]}),
    # address field only: short labels ("Estado", "State/Province"); "recruiting across the LATAM region?" is not one
    R(r"estado|state|\buf\b|province|region", fn=lambda f, c: {"text": P["state"], "choose": ["^" + norm(P["state"]), "^" + P["uf"].lower() + "$",
                                                                r"\(" + P["uf"].lower() + r"\)|- " + P["uf"].lower()],
                                                                "typed": P["state"][:6]} if len(norm(f["label"])) < 40 else None),
    R(r"location|localiza|onde voce (mora|reside)|reside|where are you based|em que bairro",
      fn=lambda f, c: ({"choose": YES if re.search(P["city_regex"] + r"|\b" + P["uf"].lower() + r"\b|brasil|brazil", norm(f["label"])) else NO} if yn(f) else
                       {"text": L(c, P["location_text"]["pt"], P["location_text"]["en"]), "choose": [P["city_regex"]]})),
    # compensation and contract
    # one question asking for BOTH last pay and expectation (Supergasbras 2026-11-17 got only "4500")
    R(r"(ultim[oa]|atual).*(remuneracao|salario).*(pretens|expectativa)|(last|current) (salary|pay).*(expect|desired)",
      fn=lambda f, c: None if f["kind"] in CHOICE else
      {"text": L(c, f"Último salário: R$ {_brl(P['last_salary'])} por mês. Pretensão: R$ {_brl(P['salary']['clt'])} por mês (CLT) "
                    f"ou R$ {_brl(P['salary']['pj'])} (PJ), negociável.",
                 f"Last salary: R$ {_brl(P['last_salary'], ',')} a month. Expectation: R$ {_brl(P['salary']['clt'], ',')} a month "
                 f"(CLT employee) or R$ {_brl(P['salary']['pj'], ',')} (contractor), open to negotiation.")}),
    R(r"ultimo salario|(salario|remuneracao)( bruta| liquida| mensal)? atual|current (salary|compensation)|last salary|salario anterior|ultima ?/? ?(atual )?remuneracao",
      fn=lambda f, c: _band(f, P["last_salary"]) if f["kind"] in CHOICE else
      {"text": L(c, P.get("last_salary_text", {}).get("pt") or f"Último salário: R$ {_brl(P['last_salary'])} por mês.",
                 P.get("last_salary_text", {}).get("en") or f"Last salary: R$ {_brl(P['last_salary'], ',')} a month.")}
      if re.search(r"benefic|benefit|descreva|describe", norm(f["label"])) else {"text": str(P["last_salary"])}),
    R(r"salar|pretens|remunera|compensation|expectativa|pay expectation|faixa", fn=_salary),
    R(opts=r"\bbrl\b|r\$", kinds=CHOICE, fn=lambda f, c: {"choose": [r"usd|us\$"] if c.get("currency") == "usd" else [r"brl|r\$"]}),
    R(opts=r"mensal|monthly", kinds=CHOICE, choose=[r"mensal|monthly"]),
    R(r"tipo de contrat|contract type|regime|modelo de contrat|forma de contrata",
      fn=lambda f, c: {"choose": YES} if yn(f) else {"choose": [r"\bclt\b|efetivo"] if c.get("contract") == "clt" else [r"\bpj\b|prestador|pessoa juridica|contractor"]}),
    R(r"aviso previo|notice period|disponibilidade para inicio|start date|quando (pode|poderia) comecar|when can you start|availability to start",
      fn=lambda f, c: {"choose": YES} if yn(f) else {"text": L(c, "Imediata", "Immediately"), "choose": [r"imediat|immediat|^0|right away"]}),
    R(r"anos de experiencia|years of (professional )?experience|quantos anos|how many years|tempo de experiencia", fn=_years),
    # source, referral, history with the company
    R(r"como (voce )?(soube|encontrou|conheceu|ficou sabendo|chegou)|how did you (hear|find|learn|come)|onde (voce )?(viu|encontrou|descobriu|conheceu)|source|canal",
      text="LinkedIn", choose=[r"linkedin", r"redes sociais|social media"]),
    R(r"quem indicou|who referred|nome de quem|referrer", fn=lambda f, c: {"text": L(c, "Não se aplica: não fui indicado.", "N/A: not referred.")}),
    R(r"(voce )?trabalha (na|no|em|nesta) (empresa|companhia)|do you (currently )?work (at|for)|currently employed (at|by)",
      choose=NO),  # current employee of the hiring company
    R(r"\bindicad[oa]s?\b|indicacao|indicou|referred|referral|referencia interna", choose=NO + [r"nao se aplica|n/a"], text="Não"),
    R(r"politicamente exposta|politically exposed|\bpep\b", choose=NO),
    R(r"governo|government|servidor publico|public servant|setor publico|public sector|orgao publico|public (body|agency|office)",
      fn=lambda f, c: {"choose": YES, "detail": P["gov"][c["lang"]],
                       "text": ("Sim. " if c["lang"] == "pt" else "Yes. ") + P["gov"][c["lang"]]} if P.get("gov")
      else {"choose": NO, "text": L(c, "Não", "No")}),
    R(r"vinculo societario|corporate connection|conflict of interest|conflito de interesse|socio|empresa concorrente|competitor",
      choose=NO, text="Não"),
    R(r"(ja )?trabalhou (na|no|em|anteriormente)|worked (at|for)|ever worked|previously employed|ex-?colaborador|former employee|nunca trabalhei",
      choose=NO + [r"nunca|never"]),
    R(r"parente|familiar|relative|family member|membro da (sua )?familia|familia trabalha|conhece alguem|know any|parentesco|relacionamento com|relationship with|vinculo com",
      choose=NO, text="Não"),
    R(r"processo seletivo|hiring process|interviewed|entrevistado|applied (here|before)|candidatou", choose=[r"nunca|never"] + NO),
    R(r"(permite|autoriza) que seus dados|seus dados (fiquem|permane)|manter seus dados|data .*(remain|retain|keep|store)|talent pool|banco de talentos|futuras oportunidades|future (opportunities|openings|positions)",
      choose=YES),
    # personal status
    R(r"deficien|[dt]isabilit|desabilit|\bpcd\b|necessidades especiais|accommodation|adaptac|acessibilidade",
      choose=NO + [r"prefiro nao|prefer not|not to disclos"], fn=lambda f, c: {"choose": NO + [r"prefiro nao|prefer not"],
                                                                                 "text": L(c, "Não, obrigado.", "No, thank you.")}),
    R(r"autoriza.*(transcri|grava|record|inteligencia artificial)|consent.*(record|transcri)", choose=YES),  # interview AI/recording consent
    R(r"por que (trabalhar|voce quer|quer trabalhar)|why (do you want|.*interest)|o que te atrai|motivo", kinds=CHOICE,
      choose=[r"reputa|reputation", r"valores|values", r"nao conhecia|didn.?t know"]),  # truthful: knows nobody there
    R(r"rate yourself|from 1.?10|de 1 a 10|scale of 1|escala de 1|nota de 1", kinds=("text", "number", "select", "combo", "radio"),
      fn=lambda f, c: {"text": "9" if re.search(P["strong_skills_regex"], norm(f["label"])) else "8",
                       "choose": [r"^9$", r"^8$"]}),
    R(r"comfortable with .*(compensation|salary|pay)|de acordo com .*(salario|remuneracao|faixa)|accept .*(salary|compensation) range",
      fn=lambda f, c: ({"choose": YES} if max([int(x.replace(",", "").replace(".", "")) for x in re.findall(r"\d[\d,.]{2,}", f["label"])] or [0]) >= P["salary"]["usd_month"]
                       else {"unknown": True}) if yn(f) else None),  # USD floor = profile salary.usd_month
    R(r"pronome|pronoun", fn=lambda f, c: {"choose": P["pronoun_choose"] + [r"prefiro nao|prefer not"]}),
    R(r"aviso de privacidade.*(d&i|diversidade)|formulario de diversidade|diversity (form|survey|notice)",
      choose=[r"li e aceito|aceito|i (have read|accept|agree)"]),  # required consent for the D&I block
    R(r"genero|gender|\braca\b|race|etnia|ethnic|\bcor\b|orientacao sexual|sexual orientation|pronome|pronoun|veteran|^sexo",
      choose=[r"prefiro nao|prefer not|nao (desejo|quero) (informar|responder)|decline|nao especificado|not specified|not to disclos|i don.?t wish"]),
    R(r"maior de (18|idade)|18 years|over 18|at least 18", choose=YES),
    R(r"\bcnh\b|driver.?s licen|carteira de motorista|habilitacao",
      fn=lambda f, c: ({"choose": YES if P.get("cnh") else NO} if yn(f) else {"unknown": True})),
    # location and work model
    R(r"reloc|mudar de (cidade|domicilio|estado)|mudanca|willing to move", fn=lambda f, c: {"choose": YES if P["relocate"] else NO}),
    R(r"remot|home ?office|a distancia", choose=YES),
    R(r"hibrid|hybrid|presencial|on-?site|in-office|escritorio", fn=_onsite),
    R(r"(autoriza|authori[sz]ed|eligible|permiss|direito).*(brasil|brazil)", choose=YES),
    R(r"sponsor|visa|united states|\beua\b|\bus work", unknown=True),
    R(r"exclusiv|outra fonte de renda|other (job|income|employment)|conciliar",
      fn=lambda f, c: {"choose": [r"exclusiv"], "text": L(c, "Não se aplica: minha dedicação seria exclusiva.", "N/A: I would work exclusively for you.")}),
    R(r"tempo integral|full.?time|jornada|working hours|turno", choose=[r"integral|full", r"comercial"]),
    # languages and education
    R(r"ingles|english", fn=lambda f, c: _lang(f, c, "english")),
    R(r"espanhol|spanish|espanol", fn=lambda f, c: _lang(f, c, "spanish")),
    R(r"alemao|german", fn=lambda f, c: _lang(f, c, "german")),
    R(r"frances|french", fn=lambda f, c: _lang(f, c, "french")),
    R(r"italiano|italian", fn=lambda f, c: _lang(f, c, "italian")),
    R(r"portugues|portuguese", fn=lambda f, c: _lang(f, c, "portuguese")),
    R(r"(graduacao|ensino superior|degree|diploma|bacharel|formacao).*(tecnolog|computa|\bti\b|dados|sistemas|engenharia|computer|engineering|stem|exatas)",
      fn=lambda f, c: {"choose": YES if _degree_matches(f) else NO}),
    R(r"(bachelor|bacharel|graduacao|ensino superior|undergraduate|college degree|university degree)", kinds=CHOICE,
      fn=lambda f, c: ({"choose": YES} if _has_degree(("bachelor", "master", "phd")) and (
                           not re.search(r"\b(em|in)\b .*(,| ou | or )", norm(f["label"]))
                           or re.search(r"qualquer|any (field|area)", norm(f["label"])) or _degree_matches(f))
                       else {"choose": NO}) if yn(f) else None),  # field lists that miss the candidate's field -> No
    R(r"(master|mestrado|phd|doutorado|mba)", kinds=CHOICE,
      fn=lambda f, c: {"choose": YES if _has_degree(("master", "phd", "mba")) else NO} if yn(f) else None),  # finished only
    R(r"escolaridade|education level|grau de (instrucao|escolaridade)|nivel de (formacao|escolaridade)|highest (level of )?education",
      fn=lambda f, c: {"choose": _schooling()}),
    R(r"certifica|certified", unknown=True),
    # profile texts
    R(r"empresa atual|current (company|employer)", fn=lambda f, c: {"text": P["company"][c["lang"]]}),
    R(r"cargo atual|current (title|position|role)|job title|^titulo$|headline", fn=lambda f, c: {"text": P["title"][c["lang"]]}),
    R(r"resumo|summary|sobre voce|about you|apresentacao pessoal|perfil profissional", kinds=("textarea",),
      fn=lambda f, c: {"text": P["about"][c["lang"]]}),
    # generic experience / knowledge questions: the user says yes to experience
    R(r"experiencia|experience|vivencia|conhecimento|knowledge|familiar|ja (utilizou|usou|trabalhou com|atuou|construiu)|have you (used|worked|built|led)|do you have|possui|voce tem|are you able|capaz|consegue|nivel",
      kinds=CHOICE, fn=_level),
]


def load_cache():
    try:
        return json.load(open(CACHE_PATH, encoding="utf-8"))
    except Exception:
        return {}


def cache_key(f):
    return norm(f["label"])[:160]


def resolve(f, ctx, cache):
    """Answer spec for field f, from the cache first, then the rules. None = unknown."""
    k = cache_key(f)
    if k in cache:
        return dict(cache[k], source="cache")
    nl, no = norm(f["label"]), norm(" | ".join(f.get("opts") or []))
    for r in RULES:
        if r["kinds"] and f["kind"] not in r["kinds"]:
            continue
        if r["q"] and not re.search(r["q"], nl):
            continue
        if r["opts"] and not re.search(r["opts"], no):
            continue
        spec = r["fn"](f, ctx) if r["fn"] else dict(r["spec"])
        if spec is None:
            continue
        if not r["fn"]:
            spec = dict(r["spec"])
        spec.setdefault("source", "rule")
        return spec
    return None
