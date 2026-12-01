---
name: candidatura-automatica
description: Use when a job seeker in Brazil wants their agentic AI (Claude Code, Codex, Gemini CLI, Cursor, Copilot or any agent that runs commands) to run a job-application campaign for them on Windows - find openings on company career sites and public feeds (Gupy, InHire, Pandapé/InfoJobs, empregos.com.br, Workday, Greenhouse, Lever, Ashby, SmartRecruiters), build their CV in Portuguese and English, fill and submit application forms in their own Chrome, write cover letters and free-text answers from their real facts, read confirmation codes from Gmail and keep a log of every application.
---

# Candidatura Automática (auto-apply kit for Brazil)

This folder is a complete job-application kit. You (the agent) do the searching, the form filling and the writing;
the person does the logins, the CAPTCHAs, the tests and anything that speaks for them. Everything is personalised from
the candidate's own filled form (*Ficha de Candidatura*) and CV, and nothing is ever invented.

The human guide, in Portuguese, is `COMECE-AQUI.md`. Read it once so you know what the person was told.

## Order of work

1. **Read `AGENTS.md` whole.** It holds the hard rules (no invented facts, CPF never written down, passwords only in
   Windows Credential Manager, never solve CAPTCHAs or take tests, never submit without reading the review).
   Then `docs/PLAYBOOK.md` and `docs/ATS_NOTES.md` before the first application.
2. **Setup** (once): if `browser-harness` or the packages are missing, ask the person to run
   `powershell -ExecutionPolicy Bypass -File .\setup.ps1` in this folder, then open a new terminal.
3. **Personalise** (once): `prompts/01_ONBOARD.md`. It reads `forms/*.docx` and the CV in `cv/`, writes
   `config/profile.json`, `config/experiences.json` and `config/candidate_rules.md`, sets the candidate's city and job
   targets in `feeds/filters.json` and `feeds/companies.json`, and asks for everything missing in ONE message.
4. **CV**: `prompts/02_CV.md` (Portuguese and English versions, built with `tools/build_cv.py`, shown to the person).
5. **Apply** (each session): `prompts/03_APPLY.md` with a target number of applications. Report at the end: submitted,
   waiting on the person (with links), skipped and why, new questions.

## Personalisation checklist (step 3 is done only when all are true)

- `config/profile.json` has no example value left (`Maria`, `Exemplo`, `99999`, `20000-000`).
- The consent box "Autorizo candidaturas em meu nome" on the form is ticked; the other three consents are recorded in
  `config/candidate_rules.md`.
- `feeds/filters.json`: `tracks` hold the candidate's own role keywords (PT and EN); `rio_pattern` and
  `other_rj_cities` hold the candidate's city and nearby cities (the key names are historical: they mean "local area");
  `exclude_company` holds their excluded companies.
- `feeds/companies.json`: companies of the candidate's sectors and city. The `Gupy portal (search)` and
  `Empregos.com.br` entries point at the candidate's state and city.
- `python pipeline/test_rules.py --real` read line by line and every answer correct for this candidate;
  `python pipeline/test_rules.py` and `cd feeds; python -m unittest test_feeds` green.

## Never

- Put the CPF, a password or a one-time code in any file, log or message.
- Use the candidate's LinkedIn for bulk searching or Easy Apply (accounts get flagged); read only postings the person
  sends, a few a day.
- Click Submit on a form you haven't read back, or report "applied" without the site's own success text.
