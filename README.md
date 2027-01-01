# Job Application Tracker

An educational, local-first application for organizing job opportunities, applications, recruitment stages, deadlines and follow-up tasks. It is designed for an individual job seeker who needs a reliable view of progress across multiple sources.

**Status:** planning and architecture; no runnable application yet.

## Planned MVP
- Register and search opportunities and applications without duplicate applications for the same opportunity.
- Track recruitment stages with an auditable timeline.
- Show due and overdue follow-ups and a stage distribution.
- Provide a local web interface, filtering and automated tests.

## Design
Python 3.12, FastAPI, SQLite, HTML/CSS/JavaScript. The database is local, with no external services, and the initial scope is single-user, loopback-only. User-supplied job links are stored as data, never fetched by the application. Tests and demonstration use separate synthetic data only.

- [Requirements and acceptance criteria](docs/requirements.md)
- [Architecture and security](docs/architecture.md)
- [Development plan](docs/development-plan.md)

Installation, API usage, tests, demo and license will be documented when available. This private development repository is not a production service; public source release requires explicit owner approval and a license review. AI-assisted development and independent owner assessment are distinguished.
