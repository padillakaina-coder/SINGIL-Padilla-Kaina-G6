# SINGIL
*Baka Nakalimutan Mo? SINGIL Lang!* — A web-based personal borrowing, lending, and repayment tracking system built with Django and Supabase (PostgreSQL).

## Live Deployment
- **Deployment Link:** https://singil-padilla-kaina-g6.onrender.com
- **GitHub Repository:** https://github.com/padillakaina-coder/SINGIL-Padilla-Kaina-G6

*(Hosted on Render's free tier — the first request after inactivity may take 30–50 seconds while the service wakes up.)*

## Test Accounts (Test Passwords Only)
| Role | Email | Password |
|---|---|---|
| **Administrator** | `test.admin@gmail.com` | `firmtofu12345` |
| **Registered User** | `franzlarienzadius@gmail.com` | `firmtofu12345` |

## Features
**Standard Features (Project Development 1 & 4)**
- Account registration with server-side validation and hashed passwords
- Login and POST-only logout with flash messages
- Role-based dashboards (Registered User and Administrator)
- Profile view and edit with duplicate-email protection
- In-app password change (`/profile/password/`) and token-based Forgot Password email reset (`/password-reset/`)

**Core Feature (Project Development 2): Borrowing and Lending Transaction Recording with Repayments**
- Add, edit, and delete people you lend to or borrow from (deletion blocked if transactions exist)
- Add, view, filter (by Type and Status), edit, and delete borrowing and lending transactions with confirmation pages
- Record full or partial repayments; remaining balance, repayment progress bar, and status recalculate automatically
- Automatic status assignment: `Pending`, `Due Soon`, `Overdue`, `Partially Paid`, or `Paid`
- User dashboard shows personal totals owed, receivable, pending/overdue counts, and recent transactions
- Administrator dashboard shows aggregate counts only, never user transaction details

**Hardening & Deployment (Project Development 3 & 4)**
- Resolved PD2 issues: added person editing (`ISS-01`) and daily status refresh command (`ISS-02`)
- Server-side validation, business rule enforcement, and custom 404 / 403 / 500 error pages
- Role-based and per-user ownership access control (`@role_required` + `get_object_or_404`)
- Database `CheckConstraint`s, model validators, `transaction.atomic()` multi-step writes with `select_for_update()`, and `select_related`/`prefetch_related` query optimization
- 24 automated Django tests covering core and standard features
- Production deployment on Render with Gunicorn, WhiteNoise (`CompressedManifestStaticFilesStorage`), HTTPS secure cookies, and Supabase PostgreSQL

## Local Setup
1. Clone the repository and create a virtual environment:
   ```bash
   python -m venv venv
   ```
2. Activate the virtual environment and install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in `SECRET_KEY`, `DEBUG=True`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and your Supabase PostgreSQL Session Pooler values.
4. Run migrations:
   ```bash
   python manage.py migrate
   ```
5. Create an Administrator account (optional):
   ```bash
   python manage.py createsuperuser
   ```
6. Start the development server:
   ```bash
   python manage.py runserver
   ```

## Deployment Steps Followed (Render + Supabase)
1. **Production configuration (`deploy/production-settings`):**
   - Added `gunicorn` and `whitenoise` to `requirements.txt`.
   - Configured `WhiteNoiseMiddleware`, `STATIC_ROOT`, `CompressedManifestStaticFilesStorage`, `CSRF_TRUSTED_ORIGINS`, `RENDER_EXTERNAL_HOSTNAME`, `SECURE_PROXY_SSL_HEADER`, and HTTPS secure cookie settings in `config/settings.py` with `DEBUG=False` by default.
   - Created an executable Unix-LF `build.sh` script that installs dependencies, runs `python manage.py collectstatic --no-input`, and applies migrations with `python manage.py migrate`.
   - Merged changes via Pull Requests (`deploy/production-settings` -> `develop` -> `main`).
2. **Database (Supabase PostgreSQL):**
   - Connected Django to the hosted Supabase PostgreSQL database over SSL (`sslmode=require`) using the IPv4-compatible **Session Pooler** (`aws-1-ap-southeast-1.pooler.supabase.com:5432`).
3. **Hosting (Render Free Web Service):**
   - Created a new Python Web Service on Render connected to the `main` branch of this GitHub repository.
   - Configured **Build Command:** `./build.sh` and **Start Command:** `gunicorn config.wsgi:application`.
   - Set production environment variables on Render (never committed in code): `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, and `PYTHON_VERSION=3.13.3` (plus optional `EMAIL_*` SMTP settings for password reset emails).
   - Verified HTTPS public access, static assets (logo/favicon/CSS), custom 404 page on invalid URLs, role-based logins, and core feature workflows in an incognito browser window.

## Running Automated Tests
Run the full automated test suite (24 tests) with:
```bash
python manage.py test
```
For verbose output showing each individual test case:
```bash
python manage.py test -v 2
```
*(Tests automatically use an in-memory SQLite database so they run safely without touching production Supabase data.)*

## Scheduled Status Refresh
To update `Due Soon` and `Overdue` statuses daily via Windows Task Scheduler or cron, run:
```bash
python manage.py refresh_statuses
```

## Branching Strategy
- `main`: stable deployed code only (merged via Pull Request from `develop`)
- `develop`: integration branch
- `feature/*`, `fix/*`, `hardening/*`, `test/*`, `deploy/*`: work branches merged into `develop` via Pull Request

## Documentation
- Final SRS / SDD: `docs/SINGIL-Padilla-Kaina-G6-SRS.pdf`
- PD3 Hardening Report: `docs/SINGIL-Padilla-Kaina-G6-PD3.pdf`
- PD2 Completion Report: `docs/SINGIL-Padilla-Kaina-G6-PD2.pdf`
