"""Environment-driven settings with clearly labeled sample defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    business_name: str
    business_tagline: str
    business_address: str
    business_timezone: str
    business_whatsapp_number: str
    default_buffer_minutes: int
    slot_step_minutes: int
    database_url: str
    jwt_secret: str
    jwt_expire_minutes: int
    demo_admin_email: str
    demo_admin_password: str
    cors_origins: tuple[str, ...]


def load_settings() -> Settings:
    raw_origins = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())

    return Settings(
        business_name=os.getenv("BUSINESS_NAME", "Sample Itahari Salon & Grooming"),
        business_tagline=os.getenv(
            "BUSINESS_TAGLINE",
            "Demo haircut, grooming, and styling bookings",
        ),
        business_address=os.getenv(
            "BUSINESS_ADDRESS",
            "Main Road, Itahari (Sample Address)",
        ),
        business_timezone=os.getenv("BUSINESS_TIMEZONE", "Asia/Kathmandu"),
        # Clearly fake placeholder WhatsApp number — never a real phone number.
        business_whatsapp_number=os.getenv("BUSINESS_WHATSAPP_NUMBER", "9779800000000"),
        default_buffer_minutes=int(os.getenv("DEFAULT_BUFFER_MINUTES", "10")),
        slot_step_minutes=int(os.getenv("SLOT_STEP_MINUTES", "15")),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./booking_demo.db"),
        jwt_secret=(
            os.getenv("JWT_SECRET")
            or os.getenv("JWT_SECRET_KEY")
            or "change-this-demo-secret-before-deploying"
        ),
        jwt_expire_minutes=int(os.getenv("JWT_EXPIRE_MINUTES", "480")),
        demo_admin_email=os.getenv("DEMO_ADMIN_EMAIL", "owner@example.test"),
        demo_admin_password=os.getenv("DEMO_ADMIN_PASSWORD", "demo-owner-password"),
        cors_origins=origins,
    )
