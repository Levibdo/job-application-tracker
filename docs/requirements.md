# Project 10 — MVP requirements v1

## Problem
A job seeker can lose track of opportunities, duplicate applications, interviews and deadlines when information is scattered among recruitment websites, spreadsheets and messages. The application provides one private, local record. It neither finds jobs automatically nor submits applications or sends messages.

## Functional requirements and acceptance
| ID | Requirement | Acceptance |
|---|---|---|
| RF01 | Register, edit and query opportunities (company, title, source URL optional, location, work mode, employment type, notes). | Valid fields persist, invalid enum/length/URL rejected; exact normalized company/title/source identity duplicate returns conflict; manual opportunities without URL have separate identity by company/title/location/work mode. |
| RF02 | Create and edit one application per opportunity. | Duplicate application returns 409; saved opportunities without application are distinguishable; application creation records initial Applied event. |
| RF03 | Track recruitment stages: Applied, Screening, Assessment, Interview, Offer, Hired, Rejected, Withdrawn. | Permit documented forward jumps/repeated interviews via meaningful stage changes (not same-stage changes), withdrawal/rejection from active stages; terminal stages immutable for MVP. Stage change and history write one transaction; rejected transition leaves both unchanged. |
| RF04 | Capture application date, next follow-up date and optional note; preserve stage timeline. | ISO dates validated, due date may be in past; history chronological by timestamp and ID; previous events cannot be edited through API. Metadata edits do not manufacture stage events. |
| RF05 | List/filter/search and paginate opportunities/applications. | Case-insensitive company/title search, stage, work mode and due-state filters; stable ordering, bounded page size; empty lists handled. |
| RF06 | In-app reminders and dashboard. | Due today, overdue and upcoming follow-ups derived from local calendar date supplied by configured timezone (default America/Fortaleza); terminal applications excluded. Current stage counts and total applications reconcile; no outbound notification, nor misleading conversion metrics. |
| RF07 | Accessible responsive local web UI for above actions. | Forms, validation feedback, readable list or board, timeline and dashboard; no external fonts, scripts, trackers or hidden network calls. |
| RF08 | Safe, reproducible tests. | Unit and integration tests cover CRUD, duplicates, validations, transitions, transactions, date boundaries, search/filter, isolation and HTTP security; temp databases only; browser smoke and CI. |
| RF09 | Persistence and local operation. | Python venv with locked dependencies, local SQLite DB, explicit initialization; no automatic demo data in actual database; verify restart, isolated synthetic demo, secure local binding. |
| RF10 | Documentation, quality and publication. | README, architecture, limitations, demo, curriculum description, >=85/100 and no critical faults; separate autonomy assessment; source-only publication and license require explicit approval. |

## Scope exclusions
No scraping, job matching, email/calendar sync, real employer data ingestion, CV uploads, credentials, automated applications, external reminders, multi-user accounts or public deployment. No data from any connected service or employer used to develop or test. Demonstration fixtures are synthetic and created only in an explicit separate temporary/demo database. No destructive delete endpoint in MVP; preserve records and history. User-controlled disposal of their private database is outside the demo and never automatic.

## Proposed stage transitions
Applied -> Screening, Assessment, Interview, Offer, Rejected, Withdrawn.
Screening -> Assessment, Interview, Offer, Rejected, Withdrawn.
Assessment -> Interview, Offer, Rejected, Withdrawn.
Interview -> Assessment (additional test), Offer, Rejected, Withdrawn.
Offer -> Hired, Rejected, Withdrawn.
Hired, Rejected, Withdrawn are terminal; same-stage updates are rejected. Notes may record repeated events without changing stage; historical changes are append-only. Transitions not listed are rejected. No stage change inferred from inactivity.
