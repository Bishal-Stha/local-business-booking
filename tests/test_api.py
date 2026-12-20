"""API integration tests and real concurrent double-booking tests."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.config import Settings
from backend.main import create_app
from backend.models import Booking, Service
from backend.slot_engine import combine_local_utc

# Monday 2026-12-21 08:45 NPT == 03:00 UTC (before 10:00 NPT opening)
FIXED_NOW_UTC = datetime(2026, 12, 21, 3, 0, tzinfo=timezone.utc)
MON = date(2026, 12, 21)
TUE = date(2026, 12, 22)
SAT = date(2026, 12, 26)
SUN_PAST = date(2026, 12, 20)

TEST_JWT_SECRET = "test-only-secret-key-with-at-least-32-bytes"
ADMIN_EMAIL = "owner@example.test"
ADMIN_PASSWORD = "test-owner-password"


@pytest.fixture()
def app_and_client(tmp_path: Path):
    db_file = tmp_path / "booking_test.db"
    settings = Settings(
        business_name="Sample Itahari Salon & Grooming",
        business_tagline="Demo salon",
        business_address="Main Road, Itahari (Sample)",
        business_timezone="Asia/Kathmandu",
        business_whatsapp_number="9779800000000",
        default_buffer_minutes=10,
        slot_step_minutes=15,
        database_url=f"sqlite:///{db_file}",
        jwt_secret=TEST_JWT_SECRET,
        jwt_expire_minutes=60,
        demo_admin_email=ADMIN_EMAIL,
        demo_admin_password=ADMIN_PASSWORD,
        cors_origins=("http://localhost:5173",),
    )
    app = create_app(settings=settings, now_provider=lambda: FIXED_NOW_UTC)
    with TestClient(app) as client:
        yield app, client


def get_admin_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/admin/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def first_service_id(client: TestClient) -> int:
    services = client.get("/services").json()
    assert len(services) == 4
    return services[0]["id"]


def test_health_and_business_endpoints(app_and_client):
    _app, client = app_and_client
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json() == {"status": "ok", "timezone": "Asia/Kathmandu"}

    b = client.get("/business")
    assert b.status_code == 200
    body = b.json()
    assert body["name"] == "Sample Itahari Salon & Grooming"
    assert body["whatsapp_number"] == "9779800000000"
    assert body["is_sample"] is True
    assert body["today_local"] == "2026-12-21"
    assert len(body["working_hours"]) == 7


def test_availability_open_closed_and_past_date(app_and_client):
    _app, client = app_and_client
    sid = first_service_id(client)

    open_resp = client.get(f"/availability?service_id={sid}&date={MON.isoformat()}")
    assert open_resp.status_code == 200
    open_body = open_resp.json()
    assert open_body["is_closed"] is False
    assert open_body["slots"][0]["label"] == "10:00 AM"
    assert open_body["slots"][0]["start_at_utc"] == "2026-12-21T04:15:00Z"

    sat_resp = client.get(f"/availability?service_id={sid}&date={SAT.isoformat()}")
    assert sat_resp.status_code == 200
    assert sat_resp.json()["is_closed"] is True
    assert sat_resp.json()["slots"] == []

    past_resp = client.get(f"/availability?service_id={sid}&date={SUN_PAST.isoformat()}")
    assert past_resp.status_code == 422


def test_booking_lifecycle_whatsapp_link_and_cancel_frees_slot(app_and_client):
    _app, client = app_and_client
    sid = first_service_id(client)
    avail = client.get(f"/availability?service_id={sid}&date={MON.isoformat()}").json()
    target_slot = avail["slots"][0]  # 10:00 AM NPT == 04:15 UTC

    create_resp = client.post(
        "/bookings",
        json={
            "service_id": sid,
            "start_at_utc": target_slot["start_at_utc"],
            "customer_name": "Sita Sharma",
            "customer_phone": "+977 980-000-1234",
            "notes": "Short trim please",
        },
    )
    assert create_resp.status_code == 201
    booking = create_resp.json()
    assert booking["status"] == "confirmed"
    assert booking["time_label"] == "10:00 AM"
    assert booking["reference_code"].startswith("BK-")

    # Verify WhatsApp wa.me deep link content
    wa_url = booking["whatsapp_url"]
    assert wa_url.startswith("https://wa.me/9779800000000?text=")
    parsed = urlparse(wa_url)
    msg = parse_qs(parsed.query)["text"][0]
    assert booking["reference_code"] in msg
    assert "10:00 AM" in msg
    assert "Sita Sharma" in msg

    # Slot should now disappear from availability
    after_book = client.get(f"/availability?service_id={sid}&date={MON.isoformat()}").json()
    assert all(s["start_at_utc"] != target_slot["start_at_utc"] for s in after_book["slots"])

    # Admin cancels booking -> slot becomes available again
    headers = get_admin_headers(client)
    cancel_resp = client.patch(f"/admin/bookings/{booking['id']}/cancel", headers=headers)
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"

    after_cancel = client.get(f"/availability?service_id={sid}&date={MON.isoformat()}").json()
    assert any(s["start_at_utc"] == target_slot["start_at_utc"] for s in after_cancel["slots"])

    # Re-booking the cancelled slot must succeed
    rebook_resp = client.post(
        "/bookings",
        json={
            "service_id": sid,
            "start_at_utc": target_slot["start_at_utc"],
            "customer_name": "Ram Thapa",
            "customer_phone": "9800005678",
        },
    )
    assert rebook_resp.status_code == 201


def test_validation_rejects_invalid_phone_past_date_and_closed_hours(app_and_client):
    _app, client = app_and_client
    sid = first_service_id(client)
    slot_10am = combine_local_utc(MON, time(10, 0)).isoformat()

    # Invalid phone -> 422
    bad_phone = client.post(
        "/bookings",
        json={
            "service_id": sid,
            "start_at_utc": slot_10am,
            "customer_name": "Test User",
            "customer_phone": "abc-123",
        },
    )
    assert bad_phone.status_code == 422

    # Past date -> 422
    past_slot = combine_local_utc(SUN_PAST, time(10, 0)).isoformat()
    past_resp = client.post(
        "/bookings",
        json={
            "service_id": sid,
            "start_at_utc": past_slot,
            "customer_name": "Test User",
            "customer_phone": "9800001234",
        },
    )
    assert past_resp.status_code == 422

    # During lunch break -> 422
    lunch_slot = combine_local_utc(MON, time(13, 15)).isoformat()
    lunch_resp = client.post(
        "/bookings",
        json={
            "service_id": sid,
            "start_at_utc": lunch_slot,
            "customer_name": "Test User",
            "customer_phone": "9800001234",
        },
    )
    assert lunch_resp.status_code == 422

    # On Saturday (closed) -> 422
    sat_slot = combine_local_utc(SAT, time(11, 0)).isoformat()
    sat_resp = client.post(
        "/bookings",
        json={
            "service_id": sid,
            "start_at_utc": sat_slot,
            "customer_name": "Test User",
            "customer_phone": "9800001234",
        },
    )
    assert sat_resp.status_code == 422


def test_admin_auth_protection_and_wrong_password(app_and_client):
    _app, client = app_and_client
    assert client.get("/admin/bookings").status_code == 401
    assert client.get("/admin/bookings", headers={"Authorization": "Bearer bogus"}).status_code == 401
    assert client.post("/admin/blocks", json={"blocked_date": TUE.isoformat()}).status_code == 401
    assert (
        client.post(
            "/admin/login",
            json={"email": ADMIN_EMAIL, "password": "wrong-password"},
        ).status_code
        == 401
    )


def test_admin_block_removes_slots_and_unblock_restores_them(app_and_client):
    _app, client = app_and_client
    sid = first_service_id(client)
    headers = get_admin_headers(client)

    blk = client.post(
        "/admin/blocks",
        headers=headers,
        json={"blocked_date": TUE.isoformat(), "reason": "Staff Training"},
    )
    assert blk.status_code == 201
    block_id = blk.json()["id"]

    avail_blocked = client.get(f"/availability?service_id={sid}&date={TUE.isoformat()}").json()
    assert avail_blocked["is_blocked"] is True
    assert avail_blocked["block_reason"] == "Staff Training"
    assert avail_blocked["slots"] == []

    # Direct booking on blocked date fails with 409
    book_blocked = client.post(
        "/bookings",
        json={
            "service_id": sid,
            "start_at_utc": combine_local_utc(TUE, time(10, 0)).isoformat(),
            "customer_name": "Asha Rai",
            "customer_phone": "9800009999",
        },
    )
    assert book_blocked.status_code == 409

    # Delete block restores availability
    del_resp = client.delete(f"/admin/blocks/{block_id}", headers=headers)
    assert del_resp.status_code == 204
    avail_open = client.get(f"/availability?service_id={sid}&date={TUE.isoformat()}").json()
    assert avail_open["is_blocked"] is False
    assert len(avail_open["slots"]) > 0


def test_admin_services_crud_and_hours_update(app_and_client):
    _app, client = app_and_client
    headers = get_admin_headers(client)

    created = client.post(
        "/admin/services",
        headers=headers,
        json={
            "name": "Head Massage",
            "description": "Relaxing 25-minute massage.",
            "duration_minutes": 25,
            "price_npr": 400,
        },
    )
    assert created.status_code == 201
    new_id = created.json()["id"]
    assert len(client.get("/services").json()) == 5

    # Deactivate hides from public /services but remains in /admin/services
    patched = client.patch(
        f"/admin/services/{new_id}",
        headers=headers,
        json={"is_active": False, "price_npr": 450},
    )
    assert patched.status_code == 200
    assert patched.json()["price_npr"] == 450
    assert len(client.get("/services").json()) == 4
    assert len(client.get("/admin/services", headers=headers).json()) == 5

    # Update Monday working hours to 11:00 - 15:00 with no break
    put_resp = client.put(
        "/admin/hours",
        headers=headers,
        json={
            "hours": [
                {
                    "weekday": 0,
                    "is_closed": False,
                    "open_time": "11:00",
                    "close_time": "15:00",
                    "break_start": None,
                    "break_end": None,
                }
            ]
        },
    )
    assert put_resp.status_code == 200
    sid = first_service_id(client)
    mon_avail = client.get(f"/availability?service_id={sid}&date={MON.isoformat()}").json()
    assert mon_avail["slots"][0]["label"] == "11:00 AM"
    assert mon_avail["slots"][-1]["label"] == "2:30 PM"


def test_concurrent_double_booking_same_slot_returns_one_201_and_one_409(app_and_client):
    """Fire two simultaneous POST /bookings for the exact same slot."""
    app, client = app_and_client
    sid = first_service_id(client)
    slot_utc = combine_local_utc(MON, time(10, 0)).isoformat()
    barrier = threading.Barrier(2)

    def send_booking(idx: int) -> tuple[int, dict]:
        payload = {
            "service_id": sid,
            "start_at_utc": slot_utc,
            "customer_name": f"Customer {idx}",
            "customer_phone": f"980000100{idx}",
        }
        barrier.wait()
        resp = client.post("/bookings", json=payload)
        return resp.status_code, resp.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(send_booking, [1, 2]))

    statuses = sorted(code for code, _body in results)
    assert statuses == [201, 409]
    conflict_body = next(body for code, body in results if code == 409)
    assert "just taken" in conflict_body["detail"].lower()

    with app.state.session_factory() as db:
        confirmed = db.scalars(
            select(Booking).where(Booking.status == "confirmed")
        ).all()
        assert len(confirmed) == 1


def test_concurrent_overlapping_slots_returns_one_201_and_one_409(app_and_client):
    """Two simultaneous bookings for overlapping 30m slots (10:00 and 10:15)."""
    app, client = app_and_client
    sid = first_service_id(client)  # 30-minute haircut
    slot_a = combine_local_utc(MON, time(10, 0)).isoformat()
    slot_b = combine_local_utc(MON, time(10, 15)).isoformat()
    barrier = threading.Barrier(2)

    def send_booking(slot_iso: str, phone: str) -> int:
        barrier.wait()
        resp = client.post(
            "/bookings",
            json={
                "service_id": sid,
                "start_at_utc": slot_iso,
                "customer_name": "Race Tester",
                "customer_phone": phone,
            },
        )
        return resp.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(send_booking, slot_a, "9800002001"),
            pool.submit(send_booking, slot_b, "9800002002"),
        ]
        statuses = sorted(f.result() for f in futures)

    assert statuses == [201, 409]
    with app.state.session_factory() as db:
        assert len(db.scalars(select(Booking).where(Booking.status == "confirmed")).all()) == 1


def test_db_partial_unique_index_enforces_single_confirmed_booking(app_and_client):
    """Verify the database constraint itself blocks duplicate active slots."""
    app, _client = app_and_client
    start_utc = combine_local_utc(MON, time(14, 0))
    end_utc = combine_local_utc(MON, time(14, 30))

    with app.state.session_factory() as db:
        svc = db.scalar(select(Service).order_by(Service.id))
        assert svc is not None
        # First confirmed booking succeeds
        db.add(
            Booking(
                reference_code="BK-DBTEST1",
                resource_id="default",
                service_id=svc.id,
                customer_name="First",
                customer_phone="9800003001",
                start_at_utc=start_utc,
                end_at_utc=end_utc,
                status="confirmed",
            )
        )
        db.commit()

        # Second confirmed booking for exact same (resource_id, start_at_utc) fails at DB level
        db.add(
            Booking(
                reference_code="BK-DBTEST2",
                resource_id="default",
                service_id=svc.id,
                customer_name="Second",
                customer_phone="9800003002",
                start_at_utc=start_utc,
                end_at_utc=end_utc,
                status="confirmed",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # A cancelled row for the same slot is allowed (history preserved)
        db.add(
            Booking(
                reference_code="BK-DBTEST3",
                resource_id="default",
                service_id=svc.id,
                customer_name="Cancelled",
                customer_phone="9800003003",
                start_at_utc=start_utc,
                end_at_utc=end_utc,
                status="cancelled",
            )
        )
        db.commit()
