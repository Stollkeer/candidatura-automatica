# feeds: job-feed poller

One deterministic, zero-LLM job source. It reads public ATS job feeds directly (real apply URLs, no bot walls),
filters hard (Rio de Janeiro on-site/hybrid, or remote that accepts Brazil), drops what was already applied to,
and shows only NEW jobs each run. It never logs in, never applies, never sends e-mail.

Python 3.12 + `requests`, run with `PYTHONUTF8=1`. Nothing here touches `pipeline\`
(only `alerts.py` imports `ffmail.py` from it, read-only).

## Commands

```
set PYTHONUTF8=1
python poll.py run [--days 7] [--only gupy,inhire] [--company Shell] [--alerts] [--no-save] [--skip-unverified]
python poll.py verify [--only ats] [--company X]     # one cheap request per company; writes verified/last_count into companies.json
python poll.py stats                                 # companies per ATS (ok/bad/untested), seen.json size, last run counts
python -m unittest test_feeds -v                     # offline tests (fixtures/ are saved real responses)
```

`run` writes `out\<date>_candidates.jsonl` and `out\<date>_digest.md` (grouped by track, newest first) and
records every shown job in `seen.json`, so the next run only lists new ones (`--no-save` to preview without recording).
`unknown` entries are never polled; `--skip-unverified` polls only entries that `verify` marked OK (an empty board also verifies as bad until it lists a job).

## Sources (fetchers in poll.py)

Greenhouse, Lever, Ashby, Workable, Workday (list + detail only for jobs that pass the cheap title/location prefilter),
Gupy (company page `<co>.gupy.io` + `portal.gupy.io/job-search` SSR with search terms, state Rio de Janeiro and remote),
InHire (`api.inhire.app/job-posts/public/pages` with header `x-tenant: <co>`), Breezy, Pandape (best-effort HTML),
Jobs2Web/Radancy `data-row` sites (Wella), Himalayas and Jobicy (aggregators), SmartRecruiters.

Politeness: `robots.txt` is fetched and cached per host and obeyed (wildcards supported); 1 to 2 s between requests to the
same host; generic User-Agent with no personal data; timeouts; every failure is logged and skipped, never fatal; no cookies kept.
Known robots blocks: `api.smartrecruiters.com` (all agents), Himalayas `page=` parameter (so one page per search term),
UNDP / UN careers. Those are respected, not bypassed.

## Filters (`filters.json`, editable regexes)

- `tracks`: title keywords, PT + EN, first match wins: procurement (compras, suprimentos, supply chain, demand planning,
  logistics...), recruiting, assistant (executive assistant, chief of staff...), data_ai (dados, BI, automação, processos,
  melhoria contínua, operations...).
- `exclude_title`: estágio/intern/trainee/aprendiz, engenheiro (unless data/automation), software/developer/devops roles,
  director/VP/head, trades. `exclude_description`: 8+ years, CREA. `exclude_company`: the candidate's excluded companies (set during onboarding).
- Location: Rio de Janeiro city (not Macaé, Niterói, etc.), or remote with Brazil/LATAM/Americas/worldwide, or a bare
  "Remote" with no region. Remote tied to US/EU/other countries is dropped, also when the description says US-only.
- `--days N` (default 7) is the posting-age window; jobs with no date are kept.

## Dedupe

`data\applied_index.txt` and the rows + status bullets of `data\APPLICATIONS.md` (company + title fuzzy match, and
job id / URL id found anywhere in those files), then `seen.json` (this tool's own history). Delete a key from `seen.json`
to see a job again.

## Add a company

Append to `companies.json`, then `python poll.py verify --company "Name"`:

| ats | fields | how to find |
|---|---|---|
| greenhouse / lever / ashby / workable / breezy / pandape | `slug` | `boards.greenhouse.io/<slug>`, `jobs.lever.co/<slug>`, `jobs.ashbyhq.com/<slug>`, `apply.workable.com/<slug>`, `<slug>.breezy.hr`, `<slug>.pandape.infojobs.com.br` |
| gupy | `slug` | `<slug>.gupy.io` |
| inhire | `slug` | `<slug>.inhire.app/vagas` |
| workday | `tenant`, `wd` (wd1/wd3/wd5), `site`, optional `search` | `https://<tenant>.<wd>.myworkdayjobs.com/<site>` |
| datarow | `base`, `search` | sites whose search page has `<tr class="data-row">` |
| himalayas / jobicy / gupy_portal | `terms` / `geos` / `terms`+`states` | edit the search terms |
| unknown | notes only | companies with no machine-readable feed (kept as a reminder, verify skips them) |

## Alert e-mails (optional)

`python poll.py run --alerts` also reads Indeed / LinkedIn / Gupy / InfoJobs alert e-mails from the candidate's Gmail in Firefox
(WebDriver BiDi :9333, via `pipeline\ffmail.py`; refuses if the signed-in address is not the candidate's; never Chrome).
Standalone: `python alerts.py --days 3`. The parsers are tested only against synthetic fixtures; check the first live run by eye.
