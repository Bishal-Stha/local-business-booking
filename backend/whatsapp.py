"""WhatsApp click-to-chat (wa.me) confirmation URL builder."""

from __future__ import annotations

import re
from urllib.parse import quote


def sanitize_whatsapp_number(phone: str) -> str:
    """Keep only digits as required by the wa.me URL format."""
    return re.sub(r"\D+", "", phone)


def build_whatsapp_confirmation_url(
    *,
    business_whatsapp_number: str,
    business_name: str,
    reference_code: str,
    service_name: str,
    date_label: str,
    time_label: str,
    customer_name: str,
    customer_phone: str,
) -> str:
    """Build a prefilled WhatsApp confirmation deep link for a confirmed booking."""
    target = sanitize_whatsapp_number(business_whatsapp_number)
    message = (
        f"Hello {business_name}, I just booked an appointment.\n"
        f"Ref: {reference_code}\n"
        f"Service: {service_name}\n"
        f"Date: {date_label}\n"
        f"Time: {time_label} (Asia/Kathmandu)\n"
        f"Name: {customer_name}\n"
        f"Phone: {customer_phone}\n"
        f"(Sample booking demo)"
    )
    return f"https://wa.me/{target}?text={quote(message, safe='')}"
