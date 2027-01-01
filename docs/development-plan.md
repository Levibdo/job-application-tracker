# Delivery sequence

| Stage | Deliverable | Gate |
|---|---|---|
| 1 Planning | Requirements, scope and acceptance | Documented RF01–10 |
| 2 Architecture | Data model, API/security design, private repository | Design reviewed; no real data |
| 3 Core API | Schema, persistence, opportunities/applications CRUD/query | Isolated tests, duplicates, validation |
| 4 Workflow | Transactional transitions, history, dates | Rollback/concurrency and date tests |
| 5 Interface | Responsive local list, forms, filters, timeline | Browser smoke, accessibility |
| 6 Dashboard | Stage distribution and due-state reminders | Reconciled counts, calendar boundaries |
| 7 Verification | CI, dependency audits, privacy review and Linux Mint | >=85/100, no critical issues, evidence |
| 8 Release | README, demo, career description and portfolio review | Explicit publication/license approval |

Stages 1–6 and CI can be performed remotely. Local validation on owner Linux Mint: isolated locked dependency installation, test run, browser demo with separate synthetic DB, restart persistence, loopback security and repo cleanliness. No real job records or accounts imported. Independent technical autonomy is measured separately.
