# Local Business Booking

A mobile-first booking system prototype for a sample local business (**Sample Itahari Salon & Grooming**). It handles time slot calculation in `Asia/Kathmandu` (UTC+5:45), prevents double-bookings under concurrent requests, generates a prefilled WhatsApp confirmation link, and includes a lightweight owner admin view.

> **Sample business notice:** This is a portfolio prototype, not a live shop. The business name, address, admin credentials, and WhatsApp number (`9779800000000`) are placeholders.

## Slot engine & timezone discipline

All timestamps are stored in **UTC** and converted to **`Asia/Kathmandu` (UTC+5:45)** via Python's `zoneinfo.ZoneInfo("Asia/Kathmandu")` for schedule math and display (for example, `10:00 AM NPT` is `04:15 UTC`).

The pure calculation logic lives in `backend/slot_engine.py` with no database or web imports. It handles:
- Per-weekday working hours (Sun–Fri open, Saturday closed by default)
- Multiple break windows (e.g. `13:00–14:00` lunch break)
- Symmetric turnaround buffer between confirmed bookings (while still allowing a slot to end right at closing time or lunch start)
- Full-day blocked dates and past-slot exclusion for today
- Cancelled bookings ignored so freed slots become available again

Unit tests live in `tests/test_slot_engine.py` and pass with `pytest tests/test_slot_engine.py`.

## Database, double-booking protection & admin auth

SQLAlchemy 2.x models live in `backend/models.py`:
- `business_settings`, `services`, `working_hours`, `blocked_dates`, `bookings`, and `admin_users`
- Active double-booking protection uses a **partial unique index** `uq_bookings_resource_start_confirmed` on `(resource_id, start_at_utc) WHERE status = 'confirmed'` (supported by both SQLite and PostgreSQL). That guarantees two simultaneous requests cannot both reserve the exact same slot while keeping cancelled bookings as history and allowing cancelled slots to be booked again.
- Owner login uses **Argon2id** password hashing (`argon2-cffi`) and **HS256 JWT** tokens (`PyJWT`).
- `backend/seed.py` is idempotent and seeds the sample business (`Sample Itahari Salon & Grooming`), 4 services, Sun–Fri `10:00–19:00` hours (with `13:00–14:00` break, Saturday closed), and 1 local demo admin user (`DEMO_ADMIN_EMAIL` / `DEMO_ADMIN_PASSWORD`).

## API endpoints

Public (no account required):
- `GET /health` — liveness check and configured timezone
- `GET /business` — sample business profile, working hours, and upcoming blocked dates
- `GET /services` — active bookable services
- `GET /availability?service_id=&date=YYYY-MM-DD` — live available slots (rejects past dates with `422`)
- `POST /bookings` — re-validates the slot inside a transaction, returns `409 Conflict` (`"This slot was just taken. Please pick another time."`) on race conditions, and returns a prefilled WhatsApp `wa.me` confirmation URL

Owner admin (JWT Bearer via `POST /admin/login`):
- `POST /admin/login`
- `GET /admin/bookings`, `PATCH /admin/bookings/{id}/cancel`
- `GET /admin/blocks`, `POST /admin/blocks`, `DELETE /admin/blocks/{id}`
- `GET /admin/services`, `POST /admin/services`, `PATCH /admin/services/{id}`
- `GET /admin/hours`, `PUT /admin/hours`

## Tests & CI

`tests/test_slot_engine.py` (22 unit tests) and `tests/test_api.py` (10 integration & concurrency tests) verify:
- Slot boundaries, closing time, lunch breaks, buffer collisions, Saturday closed, blocked dates, past slots today, and `Asia/Kathmandu` (`10:00 NPT == 04:15 UTC`)
- Full booking lifecycle, WhatsApp `wa.me` link contents, cancel-and-rebook flow, invalid phone / past date `422`, and admin JWT protection
- Real concurrent race tests (`ThreadPoolExecutor` + `threading.Barrier`) firing two simultaneous `POST /bookings` requests for both the exact same slot and overlapping slots — exactly one returns `201 Created` and one returns `409 Conflict`
- Direct database enforcement of the partial unique index (`IntegrityError` on duplicate confirmed slots)

GitHub Actions (`.github/workflows/ci.yml`) runs the markdown check and `pytest` on every push.

## Frontend UI

The React + Vite frontend (`frontend/`) is designed mobile-first (tested at 390px phone width and desktop) with minimal dependencies (`react`, `react-dom`, `vite`, `@vitejs/plugin-react`):
- **Customer flow** (no login): service picker → next-14-day date picker (flags closed & blocked days) → slot grid → name/phone form → confirmation screen with a prefilled WhatsApp `wa.me` button. On a `409 Conflict`, it shows the message and refreshes slots automatically.
- **Owner admin view**: Argon2/JWT login → bookings list with date filter & Cancel button → block/unblock holiday dates → view, hide/show, and add services.

## Status

- [x] Scaffold, `.gitignore`, `.env.example`, `requirements.txt`
- [x] Pure `slot_engine.py` + `Asia/Kathmandu` helpers + unit tests
- [x] SQLAlchemy models with double-booking protection, JWT admin auth, and seed script
- [x] FastAPI public and admin endpoints with WhatsApp confirmation URLs
- [x] API and concurrent double-booking tests plus CI workflow
- [x] Mobile-first React + Vite customer and admin UI
