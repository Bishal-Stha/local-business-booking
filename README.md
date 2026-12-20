# Local Business Booking

A mobile-first booking system prototype for a sample local business (**Sample Itahari Salon & Grooming**). It handles time slot calculation in `Asia/Kathmandu` (UTC+5:45), prevents double-bookings under concurrent requests, generates a prefilled WhatsApp confirmation link, and includes a lightweight owner admin view.

> **Sample business notice:** This is a portfolio prototype, not a live shop. The business name, address, admin credentials, and WhatsApp number (`9779800000000`) are placeholders.

## Status

Scaffolding in progress. Upcoming milestones:
- Pure slot engine with `Asia/Kathmandu` (UTC+5:45) helpers and unit tests
- SQLAlchemy models with database-level double-booking protection and JWT admin auth
- FastAPI public and admin endpoints with WhatsApp confirmation URLs
- API and concurrent double-booking tests plus CI workflow
- Mobile-first React + Vite customer and admin UI
