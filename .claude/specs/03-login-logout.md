# Spec: Login and Logout

## Overview
This step lets a registered user sign in and out of Spendly. It builds on
the data layer from Step 1 and the account creation flow from Step 2:
submitting the existing `login.html` form must verify the email/password
against the `users` table and start a session, and a new `/logout` route
must end that session. This introduces Spendly's first use of server-side
session state (`flask.session`), which every future authenticated feature
(profile, expense CRUD) will depend on. A successful login redirects to
`/profile` — the next roadmap step — even though it is currently just a
placeholder response.

## Depends on
- Step 1 (Database Setup) — requires `get_db()` and the `users` table
  (`id`, `name`, `email`, `password_hash`, `created_at`).
- Step 2 (Registration) — requires `get_user_by_email(email)` in
  `database/db.py` and at least one registered account to log in with.

## Routes
- `GET /login` — renders the sign-in form — public (already exists, unchanged)
- `POST /login` — validates credentials, starts a session on success and
  redirects to `/profile`, or re-renders the form with an error on failure — public
- `GET /logout` — clears the session and redirects to `/` (landing page) — logged-in
  (if hit with no active session, redirect to `/` without error)

## Database changes
No database changes. `get_user_by_email(email)` already exists in
`database/db.py` (added in Step 2) and is sufficient — the login route
fetches the user by email and verifies the password with
`werkzeug.security.check_password_hash` directly in `app.py`, mirroring how
validation logic already lives in the route for `/register`.

## Templates
- **Create:** none
- **Modify:**
  - `templates/login.html` — repopulate the `email` input
    (`value="{{ email or '' }}"`) when the form is re-rendered after a
    failed login, so the user isn't forced to retype it. Never repopulate
    the password field.
  - `templates/base.html` — the navbar (`nav-links`) must reflect session
    state: when logged out, show "Sign in" / "Get started" as today; when
    logged in, show a "Sign out" link (pointing to `/logout`) instead.

## Files to change
- `app.py` — set `app.secret_key` for session support; change `/login` to
  accept `GET` and `POST`; on `POST`, look up the user, verify the password
  hash, and either set `session["user_id"]` and redirect to `/profile`, or
  re-render `login.html` with a generic error; replace the `/logout` stub
  with real logic that clears the session and redirects to `/`
- `templates/login.html` — repopulate `email` on error (see Templates)
- `templates/base.html` — conditional nav links based on session (see Templates)

## Files to create
- None

## New dependencies
No new dependencies. `werkzeug.security.check_password_hash` is already
available alongside `generate_password_hash`.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug — verify with
  `werkzeug.security.check_password_hash`, never compare plaintext
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Use Flask's built-in `session` for auth state; set `app.secret_key`
  (e.g. `os.environ.get("SECRET_KEY", "dev-secret-key")`) — sessions won't
  work without it
- Show one generic error ("Invalid email or password.") for both a
  nonexistent email and a wrong password — never reveal which one was wrong
- On login failure, re-render `login.html` with `error` set and HTTP 200
  (don't redirect, so the message is visible)
- `/logout` must fully clear the session (`session.clear()`), not just
  remove `user_id`
- Never log or echo the submitted password back into a template

## Definition of done
- [ ] Submitting `/login` with a correct email/password redirects to
      `/profile` and establishes a session (a subsequent request still
      shows the session as logged in)
- [ ] Submitting `/login` with a wrong password shows "Invalid email or
      password." and does not start a session
- [ ] Submitting `/login` with an email that isn't registered shows the
      same "Invalid email or password." message (no distinction from a
      wrong password)
- [ ] Re-rendered login form after an error keeps the previously typed
      email but never the password
- [ ] Visiting `/logout` while logged in clears the session and redirects
      to `/`
- [ ] Visiting `/logout` while logged out redirects to `/` without error
- [ ] Navbar shows "Sign out" when logged in and "Sign in" / "Get started"
      when logged out
- [ ] `GET /login` still renders the empty form as before
- [ ] App starts and runs with no errors after the change
