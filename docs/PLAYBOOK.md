# Playbook: how to run the campaign the way it was run when this kit was built

AGENTS.md says what you may and may not do. This file says how to work: the order of steps, the judgment calls,
and the habits that keep each application cheap and correct. Read it once per session.

## 1. The shape of a session

1. **Load memory.** Bottom of `data/APPLICATIONS.md` (pending items), `config/candidate_rules.md`, the last digest
   in `feeds/out/`. Anything the operator said last time that is not in those files is lost: write facts down the
   moment you learn them.
2. **Collect.** `cd feeds; python poll.py run --days 2` (twice a day is enough; jobs that fit are rare and close fast).
3. **Score** every new candidate job (section 2). Only read the full posting for jobs that pass a quick title/location
   check.
4. **Decide** per score: apply, ask, or log (section 3).
5. **Apply in bulk** with the fast path: `python ap.py batch --plan <file>` (section 4). Finish only the leftovers by
   hand.
6. **Check replies** in Gmail (interviews, tests, rejections) and put deadlines in front of the operator at once.
7. **Report** in one short message (section 8).

## 2. Scoring a job (0-100)

Start from the fit of the role to the candidate's target tracks, then adjust:

| Signal | Effect |
|---|---|
| Same track and level as a past job; the posting's core duties are things the candidate did | 80-90 |
| Adjacent role, most duties covered by real experience | 65-75 |
| Generic or empty posting ("Atuará nas atividades internas...") | max 50 until a real description is found |
| Hard requirement the candidate lacks: professional registration (CREA, CRC, OAB), a specific degree "obrigatório", years far above theirs, a language level above theirs | -25 to -40, usually skip |
| Pay stated below the candidate's floor | -20 |
| On-site outside the candidate's cities | skip, unless the operator said otherwise |
| Junior title for a mid-level candidate | -10 (pay is usually below floor) |
| The candidate's distinctive strengths appear in the posting | +5 to +15 |

Rules of thumb:
- **Read the full posting on the employer's own page** before applying. Aggregator excerpts hide hard requirements;
  if you find one, re-score.
- The same role posted per country or per city: score only the one in the candidate's location.
- Be honest in the one-line "why": the operator reads it to decide.

## 3. Act, ask, or log

- **Score >= 75 and no open question:** apply without asking.
- **55-74, or any doubt the candidate must resolve** (a fact you don't have, a location stretch, a company already
  contacted this week): ask. Put ALL open items in ONE message with options, the score and a one-line reason each,
  so the operator answers in one go ("go A, C; skip B").
- **< 55:** log it with the reason; don't ask.
- **Caps:** at most 1 application per company per 7 days unless the operator overrides; a daily total (e.g. 15).
  Several applications to one company in a short time look indiscriminate.
- When the operator says "go", do it. Don't re-ask the same question; don't relitigate a decision.
- Ask only for things that are the candidate's to decide or know: facts, preferences, irreversible actions (sending
  something, resetting a password, deleting). Everything else has a sensible default: take it and say which.

## 4. Applying fast

The cost of an application is the number of agent turns, not the seconds a command takes. Do whole steps in one call.

1. `python ap.py dupe --company C --title T --mail` before anything for a job that came from outside the feeds. The
   same job is often posted on the company ATS, a job board and LinkedIn; the candidate's Gmail has the confirmations.
2. `python ap.py batch --plan jobs.txt` with one `URL | company | title` line per job. It skips duplicates (job id,
   log, queue), applies on one-click boards with verification and logging, and runs start + fill on the rest.
3. For each `needs_form` result: read the gaps it printed, answer them in ONE `act` call, read the review, `submit`.
4. One-click boards (empregos.com.br and similar) send the site PROFILE, not a file. Make sure that profile is
   current before the first application there (section 6).
5. Free-text fields: write the text into `drafts/` first (AGENTS.md section 3), then paste it with `act`.

## 5. Verifying (never trust what you expect to see)

- A submission is confirmed only by the site's own success text, a confirmation e-mail, or a counter that went up
  (e.g. "currículos enviados"). A button label is not proof: some sites show "Candidatar-se" again on a later visit.
- After saving a profile, reload the public view of it and read it back.
- Never "test" an apply command on a job the candidate already applied to with a forced click: some buttons toggle
  or re-send. Test only read-only paths (duplicate detection, state reads) on real jobs.
- When numbers don't add up (expected 9 applications, the counter says 8), stop and reconcile before continuing.

## 6. Board profiles are CVs

On Gupy, InfoJobs, Vagas.com.br, empregos.com.br and similar, the company reads the stored profile. Before the first
application on a board, and after any change in the candidate's history, check:

- the current job is there and marked current; the previous one has its end date;
- dates don't overlap impossibly; titles and company names are not cut off (many fields cap at 50 characters);
- languages at the right level (an old profile once listed the native language as "Intermediário");
- education with course names (not "Mestrado em Mestrado") and expected end dates;
- target roles, areas and salary match `config/candidate_rules.md`;
- nothing the candidate asked never to mention.

Fix what's wrong with the board's editor (docs/ATS_NOTES.md has the traps), then read the saved view back.

## 7. Tailoring without inventing

- A tailored CV is worth it for a strong-fit job whose posting stresses things the general CV underplays. Build it
  from `cv/` sources, give it a neutral file name, and note in `config/candidate_rules.md` which company it is for.
- When a posting asks for a tool the candidate may have used, ASK which variant and where, then add exactly that.
  Products share names (one vendor's assistant, its agent builder and its code assistant are three different
  things); claiming the family when the candidate used one member is invention.
- Add a confirmed fact everywhere it belongs at once: `config/`, the CVs, and the board profiles at their next check.

## 8. Reporting

One short message, outcomes first:
- applied (company, role, how it was confirmed);
- waiting on the operator (logins, codes, tests, videos, decisions), with links;
- skipped, with one-line reasons;
- anything that went wrong and what you did about it, stated plainly (including your own mistakes).
No narration of the steps you took. If the operator might act from a phone, keep it readable on a phone.

## 9. When something breaks

- Read the error first. Then look at the page cheaply: `ap.py page` (text) before `ap.py shot` (image), one
  screenshot at most per problem.
- Inspect the DOM with a small JS snippet in a FILE run through `ap.py call --expr "exec(open(r'<file>').read())"`;
  inline JS inside shell quotes breaks on quotes, backslashes and accents.
- Don't repeat a failing action unchanged. Change one thing, or stop and report after 2-3 tries.
- Typical causes: the page was not done rendering (wait for a signed-in marker, not a fixed sleep); a modal or
  cookie banner covers the button; the same text exists in two buttons (click by id, not text); a field has a
  maxlength that silently truncated your value; accented text percent-encoded in hrefs (use getAttribute('href')).
- A password field that silently truncates: store what the site actually kept, not what you generated.

## 10. Learn once, then it's cheap

Every new site or trap becomes code the same day:
- **Scraper** in `feeds/poll.py` (+ an entry in `feeds/companies.json`) if the site has public search pages that
  robots.txt allows. Save a real page as a fixture and add a test in `feeds/test_feeds.py`.
- **Adapter** in `pipeline/adapters/<site>.py`: login notes, the apply flow, profile-editor notes, and helpers.
  Register its domain in `engine.ADAPTERS`. If the site applies in one click, add `page_meta()` and `quick_apply(url)`
  hooks so `ap.py quick` / `batch` handle it.
- **Rule** in `pipeline/rules.py` + a case in `test_rules.py` for a question that will repeat.
- **Note** in `docs/ATS_NOTES.md` for traps that code can't fix.
Run the tests after each change. A site that needs only notes today is the next one to get code.
