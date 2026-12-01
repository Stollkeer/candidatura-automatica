# Prompt 03: application session

Say to your agentic AI (Claude Code, Codex, Gemini CLI, Cursor, Copilot...): "Read AGENTS.md, docs/PLAYBOOK.md and docs/ATS_NOTES.md, then follow prompts/03_APPLY.md. Target: N applications."

---

1. **Prepare.** Read the bottom of `data/APPLICATIONS.md` (pending items) and `config/candidate_rules.md`.
   Check that Chrome is open. Use Firefox with port 9333 only if codes or e-mail will be needed:
   `tools/start_firefox.ps1`.
2. **Find jobs.** Use AGENTS.md section 6, starting with `cd feeds; python poll.py run --days 7`. Open the digest in
   `feeds/out/`. Then:
   - Keep roles that match the targets (area, level, city or remote, contract, minimum pay).
   - Drop duplicates of `data/APPLICATIONS.md`.
   - Rank the rest: closest fit first, newest first.
3. **Triage each job before opening the form** (scores and thresholds: docs/PLAYBOOK.md sections 2-3). Read the posting (cheap: `ap.py page`) and decide:
   - **Apply:** the candidate meets the core requirements, or has a genuinely similar experience for them.
   - **Skip:** hard requirements they don't have (licence, degree, years far above theirs, on-site in another
     city, language they don't speak). Note one line why.
   - **Operator's list:**
     - personal login or account the candidate must create (no account consent);
     - CAPTCHA or bot wall;
     - test, assessment or video;
     - LinkedIn-only Easy Apply.
4. **Apply** with the fast path first (`ap.py batch`, docs/PLAYBOOK.md section 4), then the loop in AGENTS.md section 5
   for what is left.
   - Free-text fields: write in `drafts/<company>_<id>.md` first, following AGENTS.md section 3, then paste.
   - New reusable answers go to `ap.py answer` and `config/candidate_rules.md`.
   - E-mail-only postings: draft in `drafts/`, then `ffsend.py --draft ... --send`, only with the e-mail consent.
     Attach the CV in the posting's language.
5. **Confirmation e-mails.** Use `ap.py mailcode --from <domain>` for codes and links. Click a confirmation link
   only for an application you just made.
6. **Log every submission** in `data/APPLICATIONS.md`. `submit` logs automatically; e-mail and manual applications
   need a row added by hand. Put pending actions under the table with links.
7. **Report** (AGENTS.md section 7):
   - submitted;
   - waiting on the operator or candidate (with links);
   - skipped (with reasons);
   - questions for the candidate, all in one message.
