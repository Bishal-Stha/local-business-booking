# Local Business Booking

A mobile-first booking system prototype for a **sample** local business (**Sample Itahari Salon & Grooming**). Customers can pick a service, choose a date and free slot, and get a prefilled WhatsApp confirmation link without creating an account. Owners get a simple login to view or cancel bookings, block holiday dates, and manage services.

> **Sample prototype notice:** This is not a live shop. The business name, address, admin login defaults, and WhatsApp number (`9779800000000`) are placeholders for local demonstration only.

## How it works

### Timezone check (`Asia/Kathmandu`, UTC+5:45)
- All timestamps are stored in **UTC** in the database.
- Schedule calculation and UI display use `zoneinfo.ZoneInfo("Asia/Kathmandu")`.
- Example verified in tests: `10:00 AM NPT` on Monday, 21 Dec 2026 converts to `2026-12-21T04:15:00Z`.

### Pure slot engine (`backend/slot_engine.py`)
The slot calculation logic has no database or FastAPI imports, so every edge case is unit tested directly. Given a date, service duration, working hours, buffer minutes, blocked dates, existing confirmed bookings, and current time, it:
- skips closed days (Saturday off by default) and blocked holiday dates,
- excludes slots overlapping break windows (default `13:00–14:00` lunch break),
- allows a slot that ends right at closing time or right before a break,
- enforces a symmetric turnaround buffer between confirmed bookings (10 min default),
- hides past slots for today and ignores cancelled bookings so freed slots reopen immediately.

### Double-booking protection
Two layers stop double-bookings under concurrent requests:
1. Inside `POST /bookings`, the API re-checks overlap + buffer against confirmed bookings inside a serialized write section.
2. In the database (`backend/models.py`), a partial unique index `uq_bookings_resource_start_confirmed` enforces uniqueness on `(resource_id, start_at_utc) WHERE status = 'confirmed'`. Cancelled rows remain as history, and cancelled slots can be booked again.

On a race condition, one request gets `201 Created` and the other gets `409 Conflict` (`"This slot was just taken. Please pick another time."`).

### WhatsApp confirmation link
Instead of requiring a paid WhatsApp Business API account, `POST /bookings` returns a prefilled `https://wa.me/9779800000000?text=...` deep link with the reference code, service, date, time (NPT), customer name, and phone number.

## API overview

- **Public:** `GET /health`, `GET /business`, `GET /services`, `GET /availability?service_id=&date=YYYY-MM-DD`, `POST /bookings`
- **Admin (JWT Bearer):** `POST /admin/login`, `GET /admin/bookings`, `PATCH /admin/bookings/{id}/cancel`, `GET/POST/DELETE /admin/blocks`, `GET/POST/PATCH /admin/services`, `GET/PUT /admin/hours`

Admin passwords are hashed with Argon2id (`argon2-cffi`). Sessions use HS256 JWTs (`PyJWT`).

## Verified test & build results

- **Backend tests (`pytest -q --cov=backend`):** `32 passed in 2.22s` (`91%` overall coverage; `slot_engine.py` `96%`, `models.py` `100%`, `auth.py` `100%`, `whatsapp.py` `100%`, `schemas.py` `95%`).
  - **22 unit tests** in `tests/test_slot_engine.py` covering closing-time boundaries, lunch breaks, buffer gaps, blocked dates, Saturday closed, past slots, and `Asia/Kathmandu` conversions.
  - **10 integration & concurrency tests** in `tests/test_api.py`, including:
    - two simultaneous `POST /bookings` requests (`ThreadPoolExecutor` + `threading.Barrier`) for the exact same slot → `[201, 409]`
    - two simultaneous overlapping 30-minute slot requests (`10:00` and `10:15`) → `[201, 409]`
    - direct database insert test confirming `IntegrityError` from the partial unique index
- **Frontend build (`pnpm run build`):** passed cleanly with Vite 6 in `604ms` (`index.html` 0.44 kB, CSS 8.10 kB, JS 242.91 kB / 74.78 kB gzip).
- **CI:** `.github/workflows/ci.yml` runs the markdown check, pytest suite, and frontend production build on push and pull requests.

## Quick start (local demo)

1. **Copy env template** (optional — safe sample defaults are built in):
   ```bash
   cp .env.example .env
   ```
2. **Backend (Python 3.11+):**
   ```bash
   pip install -r requirements.txt
   python -m backend.seed
   uvicorn backend.main:app --reload --port 8000
   ```
   Demo owner login defaults come from `.env.example` (`DEMO_ADMIN_EMAIL` / `DEMO_ADMIN_PASSWORD`).
3. **Frontend (Node 22 + pnpm):**
   ```bash
   cd frontend
   pnpm install
   pnpm run dev
   ```
   Open `http://localhost:5173`. The Vite dev server proxies `/api` requests to `http://127.0.0.1:8000`.
4. **Run tests:**
   ```bash
   pytest -q
   ```

## Deployment

- **Live Frontend (Vercel):** https://local-business-booking-ui.vercel.app
  - Configured with `frontend/vercel.json` for SPA fallback routing.
  - **Automatic Browser Demo Mode:** When `VITE_API_URL` is unset on non-localhost hosts (or if the API is unreachable without `VITE_API_URL`), the frontend automatically switches to **Demo Mode (Browser Storage)** via `frontend/src/demoBackend.js`, persisting bookings, blocked dates, services, `Asia/Kathmandu` slot availability, WhatsApp `wa.me` links, and Owner demo login (`admin@example.com` / `AdminDemo123!`) in `localStorage`.
  - Set `VITE_API_URL` in Vercel project environment variables to your deployed backend URL (e.g. `https://local-business-booking-api.onrender.com`) to connect `frontend/src/api.js` to a live FastAPI backend instead.
- **Backend (Render via `render.yaml`):**
  1. Connect this repository in Render as a Blueprint (uses `render.yaml`).
  2. Render provisions the Python web service (`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`, health check `/health`), a managed PostgreSQL database wired to `DATABASE_URL`, and an auto-generated `JWT_SECRET_KEY`.
  3. Set `CORS_ORIGINS` to include your Vercel frontend URL (`https://local-business-booking-ui.vercel.app`).
- **Backend (Railway via `railway.toml`):**
  1. Create a new Railway project from this repository (uses `railway.toml` with Nixpacks and `/health` healthcheck).
  2. Add a PostgreSQL service and wire `DATABASE_URL`, set `JWT_SECRET_KEY` (or `JWT_SECRET`), and set `CORS_ORIGINS` to your Vercel frontend URL.

## Honest limitations

- **Single chair/staff by default:** The `resource_id` column is ready for multiple staff members, but the UI currently books against a single `"default"` schedule.
- **SQLite demo storage:** Good for local development and single-process demos. For multi-instance deployments, switch `DATABASE_URL` to PostgreSQL (where the same partial unique index and `SELECT ... FOR UPDATE` path apply) and replace `JWT_SECRET` with a strong random value.
- **WhatsApp click-to-chat only:** Customers tap a `wa.me` button to send the prefilled confirmation message; there is no automated server-side WhatsApp, SMS, or email sending.
- **No payments or deposits:** Bookings are reserved directly with no payment gateway integration.
- **Sample data only:** Replace the business name, address, hours, services, and `BUSINESS_WHATSAPP_NUMBER` before using this for any real shop.
