# SINGIL
Baka Nakalimutan Mo? SINGIL Lang! A web-based personal borrowing and repayment tracking system built with Django and Supabase (PostgreSQL).

## Features
**Standard Features (Project Development 1)**
- Account registration with server-side validation and hashed passwords
- Login and POST-only logout with flash messages
- Role-based dashboards (Registered User and Administrator)
- Profile view and edit with duplicate-email protection

**Core Feature (Project Development 2): Borrowing and Lending Transaction Recording with Repayments**
- Add, edit, and delete people you lend to or borrow from (deletion blocked if transactions exist)
- Add, view, edit, and delete borrowing and lending transactions with confirmation pages
- Record full or partial repayments; remaining balance and status recalculate automatically
- Automatic status assignment: `Pending`, `Due Soon`, `Overdue`, `Partially Paid`, or `Paid`
- User dashboard shows personal totals owed, receivable, and recent transactions
- Administrator dashboard shows aggregate counts only, never user transaction details

**Hardening (Project Development 3)**
- Resolved PD2 issues: added person editing (`ISS-01`) and daily status refresh command (`ISS-02`)
- Server-side validation, business rule enforcement, and custom 404 / 403 / 500 error pages
- Role-based and per-user ownership access control (`@role_required` + `get_object_or_404`)
- Database `CheckConstraint`s, model validators, `transaction.atomic()` multi-step writes, and `select_related`/`prefetch_related` query optimization
- Automated Django test suite covering core and standard features

## Setup
1. Clone the repository and create a virtual environment:
   ```bash
   python -m venv venv
   ```
2. Activate the virtual environment and install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in your `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, and Supabase PostgreSQL values.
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

## Running Automated Tests
Run the full automated test suite with:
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
- `main`: stable code only (merged via Pull Request from `develop`)
- `develop`: integration branch
- `feature/*`, `fix/*`, `hardening/*`, `test/*`: work branches merged into `develop` via Pull Request

## Documentation
- PD3 Hardening Report: `docs/SINGIL-Padilla-Kaina-G6-PD3.pdf`
