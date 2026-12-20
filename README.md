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

## Status

- [x] Scaffold, `.gitignore`, `.env.example`, `requirements.txt`
- [x] Pure `slot_engine.py` + `Asia/Kathmandu` helpers + unit tests
- [ ] SQLAlchemy models with double-booking protection, JWT admin auth, and seed script
- [ ] FastAPI public and admin endpoints with WhatsApp confirmation URLs
- [ ] API and concurrent double-booking tests plus CI workflow
- [ ] Mobile-first React + Vite customer and admin UI
