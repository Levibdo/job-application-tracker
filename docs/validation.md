# Validation and release preparation

## Verified implementation

Code baseline: `2c38f5476fb2aba61bd9e348ee3a172d1ec8faa6` (2027-01-01). GitHub Actions [run 53174484549](https://github.com/Levibdo/job-application-tracker/actions/runs/53174484549) passed the locked dependency install, 48 Python tests, real Chromium smoke (including mobile viewport and privacy), and dependency vulnerability audit. The owner ran the same 48 tests on Linux Mint, Python 3.12.3 x86_64, with all tests passing in 7.998 s.

| Local evidence | Result |
| --- | --- |
| Empty isolated database, opportunity and application creation | Pass |
| Follow-up date classification (overdue, today, upcoming, unscheduled) | Pass |
| Applied → Interview → Rejected, 3 history entries, terminal stage immutable | Pass |
| Current stage counts and exclusion of closed applications from reminders | Pass |
| Manual applied filters (all, on-site, Applied) | Pass |
| Keyboard Tab navigation | Owner confirmed |
| Narrow viewport | Chromium CI passed; separate manual narrow-window result not specifically confirmed |
| Restart, database integrity, and history persistence | Pass |
| Local binding, health 200, foreign Host 403 and security headers | Pass |
| Directory 0700, database 0600; clean Git; server stopped | Pass |

No real data, external services, automatic applications or live deployment. SQLite is not encrypted and the single trusted local OS user/process is the security boundary. The manual demo used one fictional record only. Git history review was limited to accessible diffs, common credential patterns and owner-verified commit author/committer address categories, not a guarantee of absence of all sensitive information.

## Reproduce the demo

Use Python 3.12 on Linux x86_64. Install with the hashed lock as described in the README. From the repository root, choose a **new** isolated directory and retain the explicit database path for all operations:

```bash
DEMO_DIR=$(mktemp -d "$HOME/.portfolio-job-tracker-validation.XXXXXX")
DEMO_DB="$DEMO_DIR/tracker.sqlite3"
.venv/bin/python -m tracker --db "$DEMO_DB" init
.venv/bin/python -m tracker --db "$DEMO_DB" serve
```

Open `http://127.0.0.1:18010` directly in a browser. If the port is occupied, do not stop other services; use an available port with `serve --port PORT`.

1. Verify an empty dashboard. Save a fictional opportunity, e.g. Synthetic Company 10 / Test Developer, Remote, Internship. Leave source URL blank.
2. Register one application with today's date and follow-up date. The dashboard shows one active application and one due today.
3. Edit follow-up date to yesterday, tomorrow, blank, then today, confirming each category. Click Apply filters to apply manually selected filters; clicking a dashboard count applies the corresponding filter immediately.
4. Record Applied → Interview → Rejected. Confirm three events and no active reminders or ability to reopen the terminal stage.
5. Stop with Ctrl+C, restart with the **same explicit path**, confirm preservation of records and history. Stop when finished. No cleanup or deletion is automatic. Do not use an actual personal database for the demo.

## Dependency review

Owner inspected metadata of 19 hash-locked wheels: 9 MIT, 6 BSD-3-Clause, certifi MPL-2.0, greenlet MIT AND PSF-2.0, playwright Apache-2.0, typing_extensions PSF-2.0. Browser/test tools are verification-only. This is an inventory of declared metadata, not a comprehensive legal opinion. Proposed publication includes source and documentation only; no third-party wheel or Chromium distribution, SQLite data, private credentials, personal notes or generated artifacts. Dependency vulnerability audit is point-in-time, not a guarantee. Owner approved source publication under MIT; see [LICENSE](../LICENSE).

## Portfolio summary

Developed an AI-assisted, local-first job application tracker using Python, FastAPI, SQLite and vanilla JavaScript. Implemented a transactional recruitment timeline, duplicate prevention, local-calendar follow-up classification, dashboard, paginated filters and privacy controls. Verified with 48 automated tests, Chromium CI and an isolated Linux Mint functional demonstration. The owner participated in manual testing and review. Independent technical autonomy is assessed separately; the project does not imply independent implementation mastery.

## Quality and publication gate

Provisional technical review: 90/100 (requirements 19/20, code 13/15, tests 15/15, documentation 12/15, security 9/10, architecture 9/10, local 9/10, presentation 4/5). Owner confirmed keyboard navigation and authorized separate assessment of autonomy. Manual narrow-window verification remains unconfirmed; mobile browser smoke passed remotely. Owner subsequently approved MIT and public source visibility. Publication and final portfolio completion are recorded only after successful verification. No deployment or outreach is performed.
