# Prompt 01: onboard the candidate (filled form + CV -> config/)

Say to your agentic AI (Claude Code, Codex, Gemini CLI, Cursor, Copilot...): "Read AGENTS.md, then follow prompts/01_ONBOARD.md."

---

Goal: build `config/profile.json`, `config/experiences.json` and `config/candidate_rules.md` from the candidate's
filled *Ficha de Candidatura* and current CV, then ask the candidate, in ONE message, for everything still missing.
Nothing is guessed.

1. **Read the form.** The filled .docx is in `forms/`:
   `python tools/read_ficha.py "forms/<file>.docx" --out config/ficha.json`
   Checkbox options come out as `checked` / `unchecked`; anything marked oddly comes out as `unclear` (ask about it).
   If the form came back as a PDF, photo or text, read it directly.
2. **Check consent first** (section 6, `consents`). The last box ("Autorizo candidaturas em meu nome...") must be
   ticked and the form signed or confirmed by the candidate. If it isn't, stop and tell the operator.
   Record the other three consents in `candidate_rules.md`. If a box is unticked, that action is off:
   - account creation;
   - passing on e-mail codes (if unticked, codes are asked for each time);
   - e-mail applications.
3. **Read the CV** in `cv/` (PDF: `python -c "import pypdf,sys;print('\n'.join(p.extract_text() for p in pypdf.PdfReader(sys.argv[1]).pages))" cv/<file>.pdf`;
   DOCX: python-docx). If the form gave only a link, ask the operator for the file.
4. **Write `config/profile.json`** from `config/profile.example.json`, mapping:
   | Profile field | Source |
   |---|---|
   | first / last / email / phone_intl / linkedin / github | section 1 |
   | city, district | "Cidade e bairro" |
   | salary.clt / salary.pj / salary.usd_month / last_salary | section 3 |
   | languages | section 4, as CEFR: native, c2, c1, b2, b1, a2, a1, none (Básico=a2, Intermediário=b1/b2, Avançado=c1, Fluente=c2; ask when it matters) |
   | education | "Formação" + CV; level bachelor/master/phd/mba/postgrad/technical, status finished/in_progress, dates dd/mm/yyyy, field_regex = unaccented lowercase words of the field |
   | strong_skills_regex | areas with the most years + "Ferramentas e sistemas" (unaccented, lowercase, `\|`-separated) |
   | years_default | the years in the candidate's main target area |
   | relocate | "Aceita mudar de cidade?" |
   | onsite_no_regex | cities NOT in "Cidades aceitas" |
   | title / company | current role from the CV |
   | about | 2-3 factual sentences, PT and EN (writing rules in AGENTS.md section 3) |

   Usually missing and must be asked:
   - date of birth;
   - full address (street, number, complement, CEP) and state/UF;
   - the e-mail used for LinkedIn/Gupy logins;
   - what the last salary included (benefits) for `last_salary_text`;
   - CNH (yes/no);
   - any public-sector job (`gov` text, else null);
   - pronouns, if they want them used on forms (`pronoun_choose`, e.g. `["^ela|she/her"]`).
5. **Write `config/experiences.json`** from the CV (newest first), using the same jobs in the same order in `pt` and `en`:
   - `empresa`, `cargo`, and `inicio` / `fim` as dd/mm/yyyy (`fim` null = current job).
   - `desc`: 3-6 plain sentences of facts and numbers. Pull from the CV and the "3 principais conquistas".
   - Never add a tool, number or result the candidate didn't give.
   - Ask about any month or year the CV leaves out.
6. **Write `config/candidate_rules.md`** with short dated bullets:
   - Targets: areas, roles, level, sectors, work models, accepted cities.
   - Salary figures, plus "ranges in text: negociável".
   - CNPJ/MEI status (PJ roles allowed?).
   - Start date.
   - What to stress ("O que destacar").
   - What never to mention ("O que nunca mencionar"). Treat it as absolute in all prose.
   - Excluded companies.
   - Diversity questions: "prefer not to answer" unless the candidate said otherwise.
   - The consents from step 2.
   Every later answer from the candidate is appended here, dated.
7. **Tune the job feed.**
   - `feeds/filters.json`:
     - `exclude_company`: the excluded companies.
     - `tracks`: the candidate's role keywords, PT and EN.
     - `rio_pattern` / `other_rj_cities`: the accepted cities. The names say Rio, but they are just "local area"
       patterns.
   - `feeds/companies.json`: keep the companies in the candidate's sectors and add others (with their ATS).
     The shipped list, search terms and the Rio de Janeiro scope are only an example. Replace:
     - `Gupy portal (search)`: `terms` = the candidate's roles in Portuguese; `states` = their state (plus remote).
     - `Empregos.com.br (aggregator)`: `terms` = the same roles as URL slugs; the city scope = their city
       (`scopes`: `["<cidade>-<uf>", "br"]`, e.g. `["belo-horizonte-mg", "br"]`; "br" = national search).
     - `Himalayas (aggregator)`: `terms` = the roles in English (remote jobs open to Brazil).
     - Drop companies outside the candidate's sectors and city unless they hire remotely.
   - Run `python -m unittest test_feeds` in `feeds/` afterwards.
8. **Ask once.** Send the operator one message listing every missing or unclear item, grouped and numbered.
   Don't proceed with applications until the blocking ones are answered (identity, address, salary, consent).
   CPF is NOT asked here. It's requested only when a form needs it, and then it goes only into `AP_CPF`.
9. **Check.** `python pipeline/test_rules.py --real` prints how the rules answer common questions for this
   profile. Read every line. Anything wrong goes in `config/profile.json` or as a rule in `pipeline/rules.py`.
   If you edit rules.py, `python test_rules.py` must stay green.
10. Next: `prompts/02_CV.md`.
