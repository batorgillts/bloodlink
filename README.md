# BloodLink

**Group:** 7
**Members:** Parvathi Krishnan, Miaomiao Li, Bat-Orgil Tsend-Ochir, Chenshuo Li, Shuaiyu Chen
**Course:** CS-GY 6063 Software Engineering I
**Section:** I2

BloodLink helps coordinators match blood supply with demand through donor management, inventory tracking, request matching, and forecasting blood demand. Donors can manage their profiles, view donation history and eligibility, and book appointments. Coordinators can manage donors, record donations and blood units, handle requests and reservations, review alerts, and inspect request history.

## Online demo

- [BloodLink](https://bloodlink.13-59-9-217.sslip.io/login) on AWS
- Coordinator portal login: `coordinator@example.com` / `abc123456`
- For donor access, [register a donor account](https://bloodlink.13-59-9-217.sslip.io/register).

Hosting: AWS Lightsail, Docker Compose, Caddy HTTPS, Django/Gunicorn and PostgreSQL. The deployed application uses `DEBUG=False`. Persistent database volumes retain records across application restarts.

## Release and submission documents

| Item | Reference |
|---|---|
| Final release tag | v1.0-final                                                   |
| Tested implementation snapshot | [`c009614c49715d7d19b16bdeadb0bf7adcc635a2`](https://github.com/batorgillts/bloodlink/commit/c009614c49715d7d19b16bdeadb0bf7adcc635a2) |
| Matching CI evidence | [CI run 112](https://github.com/batorgillts/bloodlink/actions/runs/48204190787) |
| Final architecture/design document | https://docs.google.com/document/d/1RC1_AZwyS7y58wOu8LrfgZtiS0Rx6YB4313lFxFRlQg/edit?usp=drive_link |
| Final product backlog | https://docs.google.com/document/d/1vHVBOUcRWT0mYwGcvgh0vbRcQGR_FwlHcoAA0D8nacY/edit?usp=drive_link |
| Final slides | https://docs.google.com/presentation/d/18XDwrfQ8vZ7awT45AmrP6SQsr6238ezf/edit?usp=drive_link&ouid=104879270967293262626&rtpof=true&sd=true |



## Prerequisites

- Git
- Python 3.12 with pip and venv
- Node.js 22.22.2 or newer in the 22.x series and npm
- Internet access for the initial dependency installation

Django is on the 5.2 line and Django REST Framework is on the 3.18 line. The authoritative dependency declarations are `requirements.txt`, `requirements-dev.txt`, `frontend/package.json`, and `frontend/package-lock.json`.

## Run from a clean clone

The local demo uses SQLite. You do not need PostgreSQL, AWS credentials or a `.env` file.

In PowerShell on Windows or Terminal on macOS and Linux, clone the repository and select the final release. **Before the release tag is published**, replace `git checkout v1.0-final` with `git checkout develop`.

```sh
git clone https://github.com/batorgillts/bloodlink.git
cd bloodlink
git checkout v1.0-final
```

Follow the instructions for your operating system from the `bloodlink` directory.

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

Push-Location frontend
npm.cmd ci
Pop-Location

powershell.exe -ExecutionPolicy Bypass -File .\start-demo.ps1
```

The launcher applies migrations, loads the configured rules and small synthetic demo dataset, then starts Django and React. Keep the terminal open. Press Ctrl+C to stop both services.

For subsequent launches, run this command from the repository root.

```powershell
powershell.exe -ExecutionPolicy Bypass -File .\start-demo.ps1
```

### macOS and Linux (Bash or Zsh)

**First-time setup.** In the first terminal, install both sets of dependencies and initialize the demo database. If your Python 3.12 executable is named `python3`, use it in place of `python3.12` after checking `python3 --version`. On Linux, install your distribution's Python 3.12 venv package if the `venv` module is missing.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
.venv/bin/python manage.py migrate --settings=config.demo_settings --noinput
.venv/bin/python manage.py seed_demo --settings=config.demo_settings
```

**Terminal 1 — start Django.** Leave this terminal running.

```sh
.venv/bin/python manage.py runserver 127.0.0.1:8001 --noreload --settings=config.demo_settings
```

**Terminal 2 — start React.** Open a second terminal in the same `bloodlink` directory. The command points Vite at the demo API on port 8001.

```sh
VITE_API_URL=http://127.0.0.1:8001 npm --prefix frontend run dev -- --host 127.0.0.1 --port 5174 --strictPort
```

Press Ctrl+C in each terminal to stop the demo. To restart, repeat only the two server commands from the repository root.

### Open the local demo (all platforms)

Open the frontend and sign in with a demo account below. The backend health check should return `{"status": "ok"}`.

| Service | URL |
|---|---|
| Frontend | http://127.0.0.1:5174 |
| Backend | http://127.0.0.1:8001 |
| Backend health check | http://127.0.0.1:8001/api/health/ |

The local demo uses `config.demo_settings` and a separate `bloodlink-demo.sqlite3` database. Restarting preserves existing passwords and account states, withdrawals, requests, reservations, and demo records.

Fresh local demo logins:

| Role | Email | Initial password |
|---|---|---|
| Coordinator | coordinator@example.com | abc123456 |
| Donor | donor@example.com | abc123456 |

If an account has been withdrawn or deleted during a previous local session, restarting does not reactivate it. These passwords are synthetic demo fixtures, not production database or infrastructure credentials.

## Environment configuration and data

- The default local demo needs no `.env` file. `config.demo_settings` fixes its local database and allowed local origins.
- Root `.env.example` documents environment-variable names for ordinary development. Django currently reads process environment variables; it does not automatically load a copied root `.env` file.
- To configure ordinary development, explicitly export variables in the shell. For example, PowerShell uses `$env:DATABASE_URL = '...'`; macOS/Linux uses `export DATABASE_URL='...'`.
- Vite has a separate `frontend/.env.example`. The Windows launcher sets `VITE_API_URL` automatically. On macOS and Linux, the Terminal 2 command sets it for that session.
- Cloud deployment uses `deploy/.env.lightsail.example` and a private `.env.lightsail` generated by `deploy/configure.py`. Docker Compose reads that file explicitly.
- `.env`, `.env.lightsail`, local databases, `.demo/`, and database backups are excluded from Git. Real credentials and private backups must not be included in the submission.
- Root `.env.example` currently includes `DEMO_PASSWORD`, which is not consumed by the current seed commands.

### Historical data for the forecast

The small startup dataset demonstrates the core workflows but does not provide enough history for a forecast. To add 13 weeks of synthetic history, run the command for your platform **once** from the repository root after the initial demo setup. Use a separate terminal if the servers are running.

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe manage.py seed_fake_data --settings=config.demo_settings --weeks 13
```

**macOS and Linux (Bash or Zsh)**

```sh
.venv/bin/python manage.py seed_fake_data --settings=config.demo_settings --weeks 13
```

The default import adds 300 synthetic donors and approximately 1,500 blood units, plus donations, requests and audit events. Thirteen seeded weeks include the current week and twelve completed weeks.

Each successful invocation adds another batch; it preserves existing records and account states. It is not required on every startup. Cloud imports require explicit cloud-demo settings and `CLOUD_DEMO_PASSWORD`.

## Tests and checks

Run the checks for your platform from the repository root after installing the dependencies.

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe -m coverage run manage.py test
.\.venv\Scripts\python.exe -m coverage report

Push-Location frontend
npm.cmd run lint
npm.cmd test
npm.cmd run build
Pop-Location
```

**macOS and Linux (Bash or Zsh)**

```sh
.venv/bin/python -m ruff check .
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python -m coverage run manage.py test
.venv/bin/python -m coverage report

npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```

CI runs the backend with PostgreSQL 16 and the frontend with Node.js 22. At the tested snapshot, CI passed 455 backend tests and 106 frontend tests. The PostgreSQL concurrency test is skipped when the backend suite uses local SQLite; this explains the local result of 454 passed and 1 skipped.

The reported 97% statement coverage applies only to `accounts`, `donors`, and `request`, as configured in `pyproject.toml`; it is not whole-repository coverage. Inventory, forecasting and frontend tests run, but those modules are not included in that percentage.

Core regression areas include registration and sign-in, donor ownership and role restrictions, donation intervals, component compatibility, expired inventory exclusion, reservation concurrency, cancellation, append-only request history, forecasting and invalid input. For traceability, the final backlog should link each story to its implementation PR and tests.

## Architecture

The browser runs a React/Vite application. In the cloud, Caddy serves the frontend over HTTPS and proxies API requests to Django/Gunicorn. Django REST Framework handles API serialization and permissions; domain workflows use service and repository modules. PostgreSQL stores cloud data, while the isolated local demo uses SQLite.

| Directory | Responsibility |
|---|---|
| `frontend/` | Donor and coordinator portals, forms, tables, charts, API client and frontend tests |
| `accounts/` | User accounts, JWT authentication, permissions and demo-data commands |
| `donors/` | Donor profiles, donations, eligibility, contact details and appointments |
| `inventory/` | Blood units, component/shelf-life rules, corrections, discards and inventory alerts |
| `request/` | Blood requests, matching, reservations, donor suggestions, cancellation and audit history |
| `forecasting/` | Weekly demand estimation, model evaluation, recommended stock and shortage risk |
| `config/` | Settings, routing, shared choices and API exception handling |
| `deploy/` | Lightsail setup, HTTPS configuration, startup, backups and operating instructions |

The forecast estimates the current week's demand using completed-week history. It displays twelve historical weeks, can train on up to fifty-two covered weeks, and requires at least four completed weeks. A Poisson model is used only when its backtest improves on the baseline; the API exposes the selected method and backtest results.

Request history is read-only and paginated: ten requests by default, at most twenty per API page. The frontend expands one request's history at a time, shows at most twenty events per event page, and wraps long matched-unit lists.

## Known limitations and remaining verification

- Actual iPhone Safari retesting after the request-history fix remains unconfirmed in the available evidence. Mobile-viewport browser checks passed, but do not establish the original phone crash's root cause.
- The frontend does not automatically renew access tokens; an expired session requires sign-in again.
- Blood inventory still loads its list without pagination. The request-history pagination fix does not change inventory pagination.

## Contribution history

The repository preserves work across feature branches and pull requests.

Core user story responsibilities:

| Member | User Stories | Implementation evidence |
|---|---|---|
| Parvathi Krishnan | US-01, US-09, US-12, US-17, US-18 | [#2](https://github.com/batorgillts/bloodlink/pull/2), [#6](https://github.com/batorgillts/bloodlink/pull/6), [#19](https://github.com/batorgillts/bloodlink/pull/19), [#23](https://github.com/batorgillts/bloodlink/pull/23), [#35](https://github.com/batorgillts/bloodlink/pull/35) |
| Miaomiao Li | US-08, US-11, US-19, US-21 | [#5](https://github.com/batorgillts/bloodlink/pull/5), [#10](https://github.com/batorgillts/bloodlink/pull/10), [#17](https://github.com/batorgillts/bloodlink/pull/17), [#24](https://github.com/batorgillts/bloodlink/pull/24) |
| Bat-Orgil Tsend-Ochir | US-02, US-06, US-07, US-16, US-21 | [#1](https://github.com/batorgillts/bloodlink/pull/1), [#9](https://github.com/batorgillts/bloodlink/pull/9), [#25](https://github.com/batorgillts/bloodlink/pull/25), [#26](https://github.com/batorgillts/bloodlink/pull/26) |
| Chenshuo Li | US-03, US-10, US-14, US-15, US-22 | [#3](https://github.com/batorgillts/bloodlink/pull/3), [#7](https://github.com/batorgillts/bloodlink/pull/7), [#18](https://github.com/batorgillts/bloodlink/pull/18), [#21](https://github.com/batorgillts/bloodlink/pull/21) |
| Shuaiyu Chen | US-04, US-05, US-13, US-20 | [#4](https://github.com/batorgillts/bloodlink/pull/4), [#8](https://github.com/batorgillts/bloodlink/pull/8), [#20](https://github.com/batorgillts/bloodlink/pull/20), [#36](https://github.com/batorgillts/bloodlink/pull/36) |

Integration, enhancements and final-demo work:

| Member                | Additional Contributions                                     | Evidence                                                     |
| --------------------- | ------------------------------------------------------------ | ------------------------------------------------------------ |
| Parvathi Krishnan     | Took a leading role in team coordination, organizing and chairing team meetings. Contributed to project documentation and presentation slides. Developed the synthetic demo-data generator and regression tests, ensuring generated records followed the application’s rules. | [#41](https://github.com/batorgillts/bloodlink/pull/41). Daily scrum and retrospective report |
| Miaomiao Li           | Implemented the weekly-demand forecast API and frontend visualization, including blood-type and component filters. Contributed to documentation updates and reviewed the Sprint 5 release and cloud historical-data import. | [#37](https://github.com/batorgillts/bloodlink/pull/37), [#43](https://github.com/batorgillts/bloodlink/pull/43), [#40](https://github.com/batorgillts/bloodlink/pull/40), [#45](https://github.com/batorgillts/bloodlink/pull/45) |
| Bat-Orgil Tsend-Ochir | Established the React/Vite foundation, shared styles, API client, and frontend CI. Added dependency security checks and enhanced forecasting with model evaluation, recommended stock, and shortage-risk indicators. Prepared the Sprint 5 release PR. | [#27](https://github.com/batorgillts/bloodlink/pull/27), [#39](https://github.com/batorgillts/bloodlink/pull/39), [#44](https://github.com/batorgillts/bloodlink/pull/44), [#40](https://github.com/batorgillts/bloodlink/pull/40) |
| Chenshuo Li           | Integrated the donor and coordinator portals, donation–inventory workflows, and appointment booking. Improved interface consistency and usability. Prepared AWS deployment and cloud demo-data imports, optimized Request history performance, and reviewed forecasting and data-generation changes. | [#28](https://github.com/batorgillts/bloodlink/pull/28), [#29](https://github.com/batorgillts/bloodlink/pull/29), [#38](https://github.com/batorgillts/bloodlink/pull/38), [#42](https://github.com/batorgillts/bloodlink/pull/42), [#45](https://github.com/batorgillts/bloodlink/pull/45), [#46](https://github.com/batorgillts/bloodlink/pull/46) |
| Shuaiyu Chen          | Consolidated setup and demo instructions into the main README and resolved documentation conflicts during sprint integration. Supported release review by reviewing and approving the AWS deployment and Request history performance improvements. | [#31](https://github.com/batorgillts/bloodlink/pull/31), [#33](https://github.com/batorgillts/bloodlink/pull/33), [#42](https://github.com/batorgillts/bloodlink/pull/42), [#46](https://github.com/batorgillts/bloodlink/pull/46) |

## AI-use disclosure

| Team Member           | Tool                           | How it was used                                              |
| --------------------- | ------------------------------ | ------------------------------------------------------------ |
| Parvathi Krishnan     | Claude - claude-opus-5-5       | Assisted in writing and testing code, and in drafting reports and slides. |
| Shuaiyu Chen          | Grok - Grok 4.7 Medium(Cursor) | Assisted in editing code and tests for US-04, US-05, US-13 and US-20, and in resolving merge conflicts in pull requests. Cursor appears in the contributors list because it pushed the conflict fixes. |
| Miaomiao Li           | Codex - GPT-6 Luna             | Assisted with code development and review, implementing features and updating tests. |
| Chenshuo Li           | Codex - GPT-6 Astra            | Assisted in eligibility rule matching, frontend design, testing, and deployment. |
| Bat-Orgil Tsend-Ochir | Claude - claude - opus-5-5     | Assisted to prototype the Poisson demand forecast and its tests, draft my PR, and tester feedback form. |
