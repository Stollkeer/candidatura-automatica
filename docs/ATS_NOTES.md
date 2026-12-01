# ATS notes (learned on real applications, Nov 2026)

These lessons come from about 100 real applications. When you learn something new about a site, add it here (dated)
and, if it will repeat, put it in code: an adapter function or a rule with a test.

## General
- **Cookie banners** often cover the submit button. Click "Rejeitar"/"Reject" first (Factorial, Gupy).
- **Autocomplete inputs** (city, company, course) clear when Escape is pressed. Pick the option with a click.
- **Date masks** drop digits if extra keys are pressed. Type the date once and read it back.
- **Phone fields** with a "(DD) NNNNN-NNNN" mask take digits only (the rules send `phone_digits`). An English form,
  or a field that already shows "+", gets `phone_intl`.
- **Currency masks with cents** turn "7000" into "70,00". `fill` retypes with two extra zeros; check the readback.
- **Conditional fields** appear after an answer and shift the ids: run `snap` again after each `act` that changes
  the form.
- **Prefilled text** is kept by `fill`. Overwrite wrong prefills with `act`, after clearing them: `act type`
  appends to textareas.
- **Final-click timeout** means the page navigated. `submit` ignores it and reads the result page.
- **Never delete form blocks because they "look empty"** right after filling them. Once, 6 experiences were deleted
  this way.
- **Aggregators** (Himalayas, Jobicy): `ap.py resolve --url` gets the real ATS link. Apply there.
- **CAPTCHA, Cloudflare or "verify you are human"**: stop. The operator does it, or the job goes on their list.

## Gupy (`<co>.gupy.io`), adapter `adapters/gupy.py`
- **Login:** the candidate signs in once in Chrome. The session cookie lasts for weeks. Automated LinkedIn SSO
  failed silently.
- **Finding jobs:** search in the browser at `https://portal.gupy.io/job-search/term=<title words>`; a company name
  in the term returns nothing. The jobId is inside the base64 of each card link. The posting is at
  `https://<co>.gupy.io/jobs/<id>`; the application at `/candidates/jobs/<id>/apply`. The page's
  `__NEXT_DATA__` holds the full posting.
- **Steps:** "Continuar" -> referral, employee and source radios -> "Salvar e continuar" -> company questions
  ("Responder agora") -> optional-questions dialog ("Enviar assim mesmo").
- **"Apresente-se" panel** (a free-text pitch): never click "Salvar e continuar" once it shows. That submits
  without the text. Use "Personalizar candidatura", paste the text, then "Finalizar candidatura".
- **Tests and games** (Gupy "testes"): the candidate does them.
- **Gupy keeps no CV file.** The structured profile (Experiência + Habilidades, max 30 skills) is what the company and
  its AI ranking read, and editing it updates every active application. Keep it complete before applying.
- **Eliminatory questions** ('Pergunta eliminatória') are the only automatic rejection, and answers cannot be edited:
  answer them only from facts in config/; if the fact is unknown, stop and ask the candidate.
- Password login (e-mail + password from the keyring) is more reliable than the SMS/e-mail code options.

## InHire (`<co>.inhire.app`), adapter `adapters/inhire.py`
- Run `ap.py call --expr "ih_full({})"`. It sets the page language to Português [BR] first, then:
  - phone country "Brasil +55" BEFORE typing the number;
  - País/Cidade through the dropdown's own search box;
  - radios by real click;
  - page 2 (diversity: prefer not to answer);
  - it then opens the questionnaire tab and prints the questions.
- Dropdown options are `[role=option]` buttons with aria-labels ("Brasil (BR)", "Rio de Janeiro - RJ").
- The questionnaire opens in a NEW tab (`form-app.inhire.app`). Activate that tab: background tabs freeze the form.
- Job list: `https://<co>.inhire.app/vagas`, scroll, links `a[href*="/vagas/"]`.

## Pandapé / InfoJobs, adapter `adapters/pandape.py`
- The flow: entry -> profile form -> screening questions.
- Collapsible sections toggle; open one only when the target field is hidden.
- Experiences and education come from `config/`.
- A confirmation e-mail must be clicked at the end (`mailcode`).

## Workday (`*.myworkdayjobs.com`), adapter `adapters/workday.py`
- **Account:** needs an account ("Criar conta": candidate e-mail + generated password in keyring), then an e-mail
  confirmation link (24 h). Skip if the account consent is off.
- **Step 1:** upload the CV through "Preencher automaticamente com base no currículo".
- **Step 2:** "Como você ficou sabendo" is a prompt field: type "LinkedIn" + Enter, then click the option.
- **Field ids go stale after every re-render.** Re-scan, and use `wd_*` helpers (wd_select, wd_prompt, wd_date,
  wd_experiences).
- **Public job feed:** `POST https://<tenant>.wdN.myworkdayjobs.com/wday/cxs/<tenant>/<site>/jobs`. Details at
  `/job/<externalPath>`. `feeds/poll.py` uses it.

## SAP SuccessFactors (`career*.sapsf.com` / `.eu`)
- The career site's "Apply now" opens a menu; the real form is on careerNN.sapsf.
- **Upload:** run `ap.py upload --text "<label>"`. It intercepts the file chooser after clicking "+"/"Edit
  document", or sets the hidden input through DOM.setFileInputFiles.
- **"Account already exists"** means a password reset through the candidate's e-mail.

## Greenhouse (`job-boards.greenhouse.io`; career pages embed it)
- One page, no account.
- React-select dropdowns open on their `[class*=control]` box; the chosen value lives in `[class*=single-value]`.
- Multi-selects ignore option clicks: type + Enter.

## Ashby (`jobs.ashbyhq.com/<board>`)
- **API:** `https://api.ashbyhq.com/posting-api/job-board/<board>`. Apply URL = jobUrl + "/application".
- **Name:** Ashby fills the name from the CV in CAPITALS. Fix the Name field.

## TOTVS (centraldocandidato.totvs.app), adapter `adapters/totvs.py`
- Login, then the profile.
- Experiences: `ap.py call --expr "tv_add_experiences(0)"`.
- Phone: digits only.

## empregos.com.br (job board), adapter `adapters/empregos.py`, scraper `feeds/poll.py` (ats "empregos")
- **Search** without a browser: `https://www.empregos.com.br/vagas/<term-slug>` (national) or
  `.../vagas/<term-slug>-em-rio-de-janeiro-rj` (city). 20 cards per page; pagination is not served to scripts, so use many
  specific terms. Terms match loosely: filter by title. The real description is on the job page.
- **Apply:** signed in, "Candidatar-se" applies in ONE click with the stored profile (no review, no upload, no
  questions); the button then reads "Candidatura enviada". `ap.py call --expr "emp_apply('<job url>')"`.
  The site PROFILE is the CV: update it BEFORE the first application (company name and job title max 50 chars;
  "Salário final" required per job; add skills one per click with ~4 s between).
- Lost password: "Esqueceu sua senha?" e-mails auto-login links (`la.aspx?hash=...`). Password fields cap at 15 chars.
- The sign-up form pre-ticks e-mail marketing: untick it. Status tracking is a paid feature.

## InfoJobs CV editor (`/candidate/cv/insert2.aspx`, Firefox), helper `pipeline/ffjs/ij_run.py`
- Sections are edited in the page and saved ONLY by "SALVAR CV" (it lands on `Default.aspx?err=1` even on success;
  verify on `/candidate/cv/detail2.aspx`).
- After opening an experience, re-set Senioridade/Área/Especialização (they can reset and the save then fails silently).
- Language levels: Básico/Intermediário/Avançado/Nativo. Objectives: max 3 areas x 3 specializations.
- Check the profile the first time: an old InfoJobs CV can list the native language as "Intermediário".

## Vagas.com.br profile editor (`/servicos/curriculo`, Firefox), helper `pipeline/ffjs/edit.py`
- Run with `FF_TAB=<tab index>`. Open blocks by `[data-testid=button-editar-...]`, not by position. The course
  (education) editor does not open: those fields must be fixed by hand.

## SÓLIDES (`*.vagas.solides.com.br`)
- The CPF is unique per account. If the candidate already has an account, use it (password reset by e-mail).

## Factorial HR (`*.factorialhr.com.br`)
- A plain form, but click "Rejeitar cookies" first. The banner covers submit, and a click on it once navigated away
  and lost the form.

## Jobbol (aggregator)
- One-page form: name, e-mail, phone, CV. Untick the job-alert box.
- The optional "Enviar pelo WhatsApp" step is the candidate's.

## Lumesse / Workable / Gravity Forms / Pipefy / Lever / Breezy
- Generic fill works (`fill` + `snap` + `act`).
- Pipefy: conditional fields shift indexes.
- Lumesse: phone country selects are separate from the number.

## LinkedIn
- **Volume:** read the hard rule in AGENTS.md about volume. The candidate's main account was flagged once.
- **Easy Apply adapter** (`adapters/linkedin.py`) exists:
  - the modal is a `<dialog>` in a shadow root;
  - the CV card is picked by file name, and the file must have been uploaded to LinkedIn by the candidate first;
  - never click "Carregar": it opens a native file dialog.
- `ap.py route --job <id>` prints the title and the external apply URL. Prefer the external ATS.

## E-mail applications
- **Draft file** `drafts/x.txt`: lines "To:", "Subject:", "Attach: <path to CV pdf>", a blank line, then the body.
- **Send:** `python pipeline/ffsend.py --draft drafts/x.txt` is a dry run that leaves the compose window open;
  add `--send` to send.
- **Check:** ffsend checks the recipient, the body and the signed-in address before sending.
