"""Idempotent seed script for the sample local salon booking database.

Usage:
    python -m backend.seed
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import hash_password
from backend.config import Settings, load_settings
from backend.db import create_db_engine, init_db, make_session_factory
from backend.models import AdminUser, BusinessSetting, Service, WorkingHours

SAMPLE_SERVICES = (
    {
        "name": "Classic Haircut",
        "description": "Tailored cut with quick rinse and tidy finish.",
        "duration_minutes": 30,
        "price_npr": 300,
    },
    {
        "name": "Beard Trim & Shape",
        "description": "Clean line-up, trim, and hot towel finish.",
        "duration_minutes": 20,
        "price_npr": 200,
    },
    {
        "name": "Haircut + Beard Combo",
        "description": "Full haircut paired with beard shaping.",
        "duration_minutes": 45,
        "price_npr": 450,
    },
    {
        "name": "Hair Wash & Styling",
        "description": "Shampoo wash, blow-dry, and everyday styling.",
        "duration_minutes": 30,
        "price_npr": 350,
    },
)


def seed_database(db: Session, settings: Settings | None = None) -> None:
    """Insert sample business config, services, working hours, and demo admin if missing."""
    cfg = settings or load_settings()

    if db.get(BusinessSetting, 1) is None:
        db.add(
            BusinessSetting(
                id=1,
                name=cfg.business_name,
                tagline=cfg.business_tagline,
                address=cfg.business_address,
                timezone=cfg.business_timezone,
                whatsapp_number=cfg.business_whatsapp_number,
                buffer_minutes=cfg.default_buffer_minutes,
                slot_step_minutes=cfg.slot_step_minutes,
            )
        )

    existing_service_names = set(db.scalars(select(Service.name)).all())
    for item in SAMPLE_SERVICES:
        if item["name"] not in existing_service_names:
            db.add(Service(**item))

    existing_weekdays = set(db.scalars(select(WorkingHours.weekday)).all())
    for weekday in range(7):
        if weekday in existing_weekdays:
            continue
        if weekday == 5:  # Saturday closed
            db.add(
                WorkingHours(
                    weekday=weekday,
                    is_closed=True,
                    open_time=None,
                    close_time=None,
                    break_start=None,
                    break_end=None,
                )
            )
        else:  # Sun-Fri 10:00-19:00 with 13:00-14:00 lunch break
            db.add(
                WorkingHours(
                    weekday=weekday,
                    is_closed=False,
                    open_time="10:00",
                    close_time="19:00",
                    break_start="13:00",
                    break_end="14:00",
                )
            )

    demo_email = cfg.demo_admin_email.lower().strip()
    existing_admin = db.scalar(select(AdminUser).where(AdminUser.email == demo_email))
    if existing_admin is None:
        db.add(
            AdminUser(
                email=demo_email,
                full_name="Sample Shop Owner",
                password_hash=hash_password(cfg.demo_admin_password),
            )
        )

    db.commit()


def main() -> None:
    settings = load_settings()
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    session_factory = make_session_factory(engine)
    with session_factory() as db:
        seed_database(db, settings)
    print(f"Seeded sample database at {settings.database_url}")
    print(f"Demo owner login: {settings.demo_admin_email} (password from DEMO_ADMIN_PASSWORD)")


if __name__ == "__main__":
    main()
