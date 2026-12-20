"""FastAPI application for the sample local business booking prototype."""

from __future__ import annotations

import secrets
import threading
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import jwt
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, selectinload

from backend.auth import create_access_token, decode_access_token, verify_password
from backend.config import Settings, load_settings
from backend.db import create_db_engine, init_db, make_session_factory, session_dependency
from backend.models import (
    AdminUser,
    BlockedDate,
    Booking,
    BusinessSetting,
    Service,
    WorkingHours,
)
from backend.schemas import (
    AdminInfoOut,
    AdminLoginRequest,
    AdminLoginResponse,
    AvailabilityOut,
    BlockedDateCreate,
    BlockedDateOut,
    BookingCreate,
    BookingOut,
    BusinessOut,
    HoursUpdateRequest,
    ServiceCreate,
    ServiceOut,
    ServiceUpdate,
    SlotOut,
    WorkingHoursOut,
)
from backend.seed import seed_database
from backend.slot_engine import (
    KATHMANDU_TZ,
    ExistingBooking,
    TimeWindow,
    WorkingHoursRule,
    compute_available_slots,
    ensure_utc,
    format_slot_label,
    has_booking_conflict,
    local_day_bounds_utc,
)
from backend.whatsapp import build_whatsapp_confirmation_url

_SQLITE_WRITE_LOCKS: dict[str, threading.Lock] = {}
_LOCK_REGISTRY_GUARD = threading.Lock()


def _get_sqlite_write_lock(database_url: str) -> threading.Lock:
    with _LOCK_REGISTRY_GUARD:
        lock = _SQLITE_WRITE_LOCKS.get(database_url)
        if lock is None:
            lock = threading.Lock()
            _SQLITE_WRITE_LOCKS[database_url] = lock
        return lock


def _parse_hhmm(value: str | None) -> time | None:
    if not value:
        return None
    hour_s, minute_s = value.split(":", 1)
    return time(hour=int(hour_s), minute=int(minute_s))


def _hours_rows_to_rules(rows: list[WorkingHours]) -> dict[int, WorkingHoursRule]:
    rules: dict[int, WorkingHoursRule] = {}
    for row in rows:
        breaks: tuple[TimeWindow, ...] = ()
        b_start = _parse_hhmm(row.break_start)
        b_end = _parse_hhmm(row.break_end)
        if b_start and b_end and b_end > b_start:
            breaks = (TimeWindow(start=b_start, end=b_end),)
        rules[row.weekday] = WorkingHoursRule(
            weekday=row.weekday,
            is_closed=row.is_closed,
            open_time=_parse_hhmm(row.open_time),
            close_time=_parse_hhmm(row.close_time),
            breaks=breaks,
        )
    return rules


def _generate_reference_code() -> str:
    return f"BK-{secrets.token_hex(3).upper()}"


def _booking_to_out(
    booking: Booking,
    business: BusinessSetting,
    tz: ZoneInfo,
    include_whatsapp: bool = False,
) -> BookingOut:
    start_utc = ensure_utc(booking.start_at_utc)
    end_utc = ensure_utc(booking.end_at_utc)
    start_local = start_utc.astimezone(tz)
    date_local = start_local.date()
    time_label = format_slot_label(start_local)
    whatsapp_url = None
    if include_whatsapp and booking.status == "confirmed":
        whatsapp_url = build_whatsapp_confirmation_url(
            business_whatsapp_number=business.whatsapp_number,
            business_name=business.name,
            reference_code=booking.reference_code,
            service_name=booking.service.name,
            date_label=date_local.strftime("%a, %d %b %Y"),
            time_label=time_label,
            customer_name=booking.customer_name,
            customer_phone=booking.customer_phone,
        )

    return BookingOut(
        id=booking.id,
        reference_code=booking.reference_code,
        resource_id=booking.resource_id,
        service_id=booking.service_id,
        service_name=booking.service.name,
        duration_minutes=booking.service.duration_minutes,
        price_npr=booking.service.price_npr,
        customer_name=booking.customer_name,
        customer_phone=booking.customer_phone,
        notes=booking.notes,
        start_at_utc=start_utc,
        end_at_utc=end_utc,
        date_local=date_local,
        time_label=time_label,
        status=booking.status,
        created_at_utc=ensure_utc(booking.created_at_utc),
        cancelled_at_utc=ensure_utc(booking.cancelled_at_utc)
        if booking.cancelled_at_utc
        else None,
        whatsapp_url=whatsapp_url,
    )


def create_app(
    settings: Settings | None = None,
    now_provider: Callable[[], datetime] | None = None,
) -> FastAPI:
    """Create and configure a FastAPI app instance."""
    cfg = settings or load_settings()
    clock = now_provider or (lambda: datetime.now(timezone.utc))
    engine = create_db_engine(cfg.database_url)
    session_factory = make_session_factory(engine)
    get_db = session_dependency(session_factory)
    bearer_scheme = HTTPBearer(auto_error=False)
    is_sqlite = cfg.database_url.startswith("sqlite")
    sqlite_lock = _get_sqlite_write_lock(cfg.database_url) if is_sqlite else None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db(engine)
        with session_factory() as db:
            seed_database(db, cfg)
        yield
        engine.dispose()

    app = FastAPI(
        title=f"{cfg.business_name} Booking API",
        version="1.0.0",
        description=(
            "Mobile-first booking API prototype with pure slot calculation, "
            "Asia/Kathmandu (UTC+5:45) timezone handling, double-booking protection, "
            "and WhatsApp confirmation links. Uses sample placeholder business data."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Expose engine & session factory for testing/inspection when needed.
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.settings = cfg

    def get_business(db: Session) -> BusinessSetting:
        biz = db.get(BusinessSetting, 1)
        if biz is None:
            seed_database(db, cfg)
            biz = db.get(BusinessSetting, 1)
        assert biz is not None
        return biz

    def get_tz(biz: BusinessSetting) -> ZoneInfo:
        try:
            return ZoneInfo(biz.timezone)
        except Exception:
            return KATHMANDU_TZ

    def get_current_admin(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
        db: Session = Depends(get_db),
    ) -> AdminUser:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
            )
        try:
            payload = decode_access_token(credentials.credentials, cfg.jwt_secret)
            email = payload.get("sub")
            if not isinstance(email, str):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid authentication token",
                )
        except jwt.PyJWTError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
            )

        admin = db.scalar(select(AdminUser).where(AdminUser.email == email))
        if admin is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Admin user not found",
            )
        return admin

    def load_day_bookings(
        db: Session,
        target_date: date,
        tz: ZoneInfo,
        resource_id: str = "default",
    ) -> list[Booking]:
        day_start_utc, day_end_utc = local_day_bounds_utc(target_date, tz=tz)
        stmt = (
            select(Booking)
            .where(
                Booking.resource_id == resource_id,
                Booking.status == "confirmed",
                Booking.start_at_utc < day_end_utc,
                Booking.end_at_utc > day_start_utc,
            )
            .order_by(Booking.start_at_utc)
        )
        if not is_sqlite:
            stmt = stmt.with_for_update()
        return list(db.scalars(stmt).all())

    # ── Public endpoints ────────────────────────────────────────────────

    @app.get("/health", tags=["public"])
    def health() -> dict[str, str]:
        return {"status": "ok", "timezone": cfg.business_timezone}

    @app.get("/business", response_model=BusinessOut, tags=["public"])
    def get_business_info(db: Session = Depends(get_db)) -> BusinessOut:
        biz = get_business(db)
        tz = get_tz(biz)
        today_local = ensure_utc(clock()).astimezone(tz).date()
        hours = list(
            db.scalars(select(WorkingHours).order_by(WorkingHours.weekday)).all()
        )
        blocks = list(
            db.scalars(
                select(BlockedDate.blocked_date)
                .where(BlockedDate.blocked_date >= today_local)
                .order_by(BlockedDate.blocked_date)
            ).all()
        )
        return BusinessOut(
            name=biz.name,
            tagline=biz.tagline,
            address=biz.address,
            timezone=biz.timezone,
            whatsapp_number=biz.whatsapp_number,
            buffer_minutes=biz.buffer_minutes,
            slot_step_minutes=biz.slot_step_minutes,
            today_local=today_local,
            working_hours=[WorkingHoursOut.model_validate(h) for h in hours],
            blocked_dates=blocks,
        )

    @app.get("/services", response_model=list[ServiceOut], tags=["public"])
    def list_public_services(db: Session = Depends(get_db)) -> list[ServiceOut]:
        rows = db.scalars(
            select(Service).where(Service.is_active.is_(True)).order_by(Service.id)
        ).all()
        return [ServiceOut.model_validate(r) for r in rows]

    @app.get("/availability", response_model=AvailabilityOut, tags=["public"])
    def get_availability(
        service_id: int = Query(..., gt=0),
        target_date: date = Query(..., alias="date"),
        db: Session = Depends(get_db),
    ) -> AvailabilityOut:
        biz = get_business(db)
        tz = get_tz(biz)
        now_utc = ensure_utc(clock())
        today_local = now_utc.astimezone(tz).date()

        if target_date < today_local:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Date cannot be in the past",
            )

        service = db.get(Service, service_id)
        if service is None or not service.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found",
            )

        hours_rows = list(db.scalars(select(WorkingHours)).all())
        rules = _hours_rows_to_rules(hours_rows)
        day_rule = rules.get(target_date.weekday())
        is_closed = day_rule is None or day_rule.is_closed

        block = db.scalar(
            select(BlockedDate).where(BlockedDate.blocked_date == target_date)
        )
        blocked_dates = {block.blocked_date} if block else set()

        bookings = load_day_bookings(db, target_date, tz=tz)
        existing = [
            ExistingBooking(
                start_at_utc=b.start_at_utc,
                end_at_utc=b.end_at_utc,
                status=b.status,
            )
            for b in bookings
        ]

        slots = compute_available_slots(
            target_date=target_date,
            service_duration_minutes=service.duration_minutes,
            working_hours=rules,
            buffer_minutes=biz.buffer_minutes,
            slot_step_minutes=biz.slot_step_minutes,
            blocked_dates=blocked_dates,
            existing_bookings=existing,
            now_utc=now_utc,
            tz=tz,
        )

        return AvailabilityOut(
            service_id=service.id,
            service_name=service.name,
            duration_minutes=service.duration_minutes,
            date=target_date,
            timezone=biz.timezone,
            is_closed=is_closed,
            is_blocked=block is not None,
            block_reason=block.reason if block else None,
            slots=[
                SlotOut(
                    start_at_utc=s.start_at_utc,
                    end_at_utc=s.end_at_utc,
                    start_local=s.start_local.isoformat(),
                    end_local=s.end_local.isoformat(),
                    label=s.label,
                )
                for s in slots
            ],
        )

    def _create_booking_tx(db: Session, payload: BookingCreate) -> BookingOut:
        biz = get_business(db)
        tz = get_tz(biz)
        now_utc = ensure_utc(clock())
        today_local = now_utc.astimezone(tz).date()

        service = db.get(Service, payload.service_id)
        if service is None or not service.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found",
            )

        start_utc = ensure_utc(payload.start_at_utc).replace(second=0, microsecond=0)
        end_utc = start_utc + timedelta(minutes=service.duration_minutes)
        target_date = start_utc.astimezone(tz).date()

        if target_date < today_local or start_utc <= now_utc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Booking time cannot be in the past",
            )

        hours_rows = list(db.scalars(select(WorkingHours)).all())
        rules = _hours_rows_to_rules(hours_rows)

        block = db.scalar(
            select(BlockedDate).where(BlockedDate.blocked_date == target_date)
        )
        if block is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"This date is blocked: {block.reason}",
            )

        # First verify the requested time falls on a valid schedule slot without considering bookings.
        schedule_slots = compute_available_slots(
            target_date=target_date,
            service_duration_minutes=service.duration_minutes,
            working_hours=rules,
            buffer_minutes=biz.buffer_minutes,
            slot_step_minutes=biz.slot_step_minutes,
            blocked_dates=(),
            existing_bookings=(),
            now_utc=now_utc,
            tz=tz,
        )
        if not any(s.start_at_utc == start_utc for s in schedule_slots):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Selected time is outside bookable working hours",
            )

        # Transactional overlap + buffer check against confirmed bookings.
        day_bookings = load_day_bookings(db, target_date, tz=tz, resource_id="default")
        existing = [
            ExistingBooking(
                start_at_utc=b.start_at_utc,
                end_at_utc=b.end_at_utc,
                status=b.status,
            )
            for b in day_bookings
        ]
        if has_booking_conflict(
            start_utc,
            end_utc,
            existing,
            buffer_minutes=biz.buffer_minutes,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This slot was just taken. Please pick another time.",
            )

        booking = Booking(
            reference_code=_generate_reference_code(),
            resource_id="default",
            service_id=service.id,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            notes=payload.notes.strip(),
            start_at_utc=start_utc,
            end_at_utc=end_utc,
            status="confirmed",
        )
        db.add(booking)
        try:
            db.commit()
        except (IntegrityError, OperationalError):
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This slot was just taken. Please pick another time.",
            )

        db.refresh(booking)
        # Ensure service relationship is populated for response serialization.
        booking.service = service
        return _booking_to_out(booking, biz, tz, include_whatsapp=True)

    @app.post(
        "/bookings",
        response_model=BookingOut,
        status_code=status.HTTP_201_CREATED,
        tags=["public"],
    )
    def create_booking(
        payload: BookingCreate,
        db: Session = Depends(get_db),
    ) -> BookingOut:
        if sqlite_lock is not None:
            with sqlite_lock:
                return _create_booking_tx(db, payload)
        return _create_booking_tx(db, payload)

    # ── Admin endpoints ─────────────────────────────────────────────────

    @app.post("/admin/login", response_model=AdminLoginResponse, tags=["admin"])
    def admin_login(
        payload: AdminLoginRequest,
        db: Session = Depends(get_db),
    ) -> AdminLoginResponse:
        email = payload.email.lower().strip()
        admin = db.scalar(select(AdminUser).where(AdminUser.email == email))
        if admin is None or not verify_password(payload.password, admin.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )
        token = create_access_token(
            subject=admin.email,
            secret=cfg.jwt_secret,
            expires_minutes=cfg.jwt_expire_minutes,
        )
        return AdminLoginResponse(
            access_token=token,
            admin=AdminInfoOut(email=admin.email, full_name=admin.full_name),
        )

    @app.get("/admin/bookings", response_model=list[BookingOut], tags=["admin"])
    def admin_list_bookings(
        target_date: date | None = Query(default=None, alias="date"),
        status_filter: str | None = Query(default=None, alias="status"),
        _admin: AdminUser = Depends(get_current_admin),
        db: Session = Depends(get_db),
    ) -> list[BookingOut]:
        biz = get_business(db)
        tz = get_tz(biz)
        stmt = select(Booking).options(selectinload(Booking.service))

        if target_date is not None:
            start_utc, end_utc = local_day_bounds_utc(target_date, tz=tz)
            stmt = stmt.where(
                Booking.start_at_utc >= start_utc,
                Booking.start_at_utc < end_utc,
            )
        if status_filter in ("confirmed", "cancelled"):
            stmt = stmt.where(Booking.status == status_filter)

        stmt = stmt.order_by(Booking.start_at_utc.asc())
        rows = list(db.scalars(stmt).all())
        return [_booking_to_out(b, biz, tz, include_whatsapp=True) for b in rows]

    @app.patch(
        "/admin/bookings/{booking_id}/cancel",
        response_model=BookingOut,
        tags=["admin"],
    )
    def admin_cancel_booking(
        booking_id: int,
        _admin: AdminUser = Depends(get_current_admin),
        db: Session = Depends(get_db),
    ) -> BookingOut:
        biz = get_business(db)
        tz = get_tz(biz)
        booking = db.scalar(
            select(Booking)
            .options(selectinload(Booking.service))
            .where(Booking.id == booking_id)
        )
        if booking is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Booking not found",
            )
        if booking.status != "cancelled":
            booking.status = "cancelled"
            booking.cancelled_at_utc = ensure_utc(clock())
            db.commit()
            db.refresh(booking)
        return _booking_to_out(booking, biz, tz, include_whatsapp=False)

    @app.get("/admin/blocks", response_model=list[BlockedDateOut], tags=["admin"])
    def admin_list_blocks(
        _admin: AdminUser = Depends(get_current_admin),
        db: Session = Depends(get_db),
    ) -> list[BlockedDateOut]:
        rows = db.scalars(
            select(BlockedDate).order_by(BlockedDate.blocked_date.asc())
        ).all()
        return [BlockedDateOut.model_validate(r) for r in rows]

    @app.post(
        "/admin/blocks",
        response_model=BlockedDateOut,
        status_code=status.HTTP_201_CREATED,
        tags=["admin"],
    )
    def admin_create_block(
        payload: BlockedDateCreate,
        _admin: AdminUser = Depends(get_current_admin),
        db: Session = Depends(get_db),
    ) -> BlockedDateOut:
        existing = db.scalar(
            select(BlockedDate).where(BlockedDate.blocked_date == payload.blocked_date)
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This date is already blocked",
            )
        row = BlockedDate(
            blocked_date=payload.blocked_date,
            reason=payload.reason.strip(),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return BlockedDateOut.model_validate(row)

    @app.delete(
        "/admin/blocks/{block_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["admin"],
    )
    def admin_delete_block(
        block_id: int,
        _admin: AdminUser = Depends(get_current_admin),
        db: Session = Depends(get_db),
    ) -> None:
        row = db.get(BlockedDate, block_id)
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Blocked date not found",
            )
        db.delete(row)
        db.commit()

    @app.get("/admin/services", response_model=list[ServiceOut], tags=["admin"])
    def admin_list_services(
        _admin: AdminUser = Depends(get_current_admin),
        db: Session = Depends(get_db),
    ) -> list[ServiceOut]:
        rows = db.scalars(select(Service).order_by(Service.id)).all()
        return [ServiceOut.model_validate(r) for r in rows]

    @app.post(
        "/admin/services",
        response_model=ServiceOut,
        status_code=status.HTTP_201_CREATED,
        tags=["admin"],
    )
    def admin_create_service(
        payload: ServiceCreate,
        _admin: AdminUser = Depends(get_current_admin),
        db: Session = Depends(get_db),
    ) -> ServiceOut:
        name = payload.name.strip()
        if db.scalar(select(Service).where(Service.name == name)) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A service with this name already exists",
            )
        row = Service(
            name=name,
            description=payload.description.strip(),
            duration_minutes=payload.duration_minutes,
            price_npr=payload.price_npr,
            is_active=payload.is_active,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return ServiceOut.model_validate(row)

    @app.patch(
        "/admin/services/{service_id}",
        response_model=ServiceOut,
        tags=["admin"],
    )
    def admin_update_service(
        service_id: int,
        payload: ServiceUpdate,
        _admin: AdminUser = Depends(get_current_admin),
        db: Session = Depends(get_db),
    ) -> ServiceOut:
        row = db.get(Service, service_id)
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found",
            )
        updates = payload.model_dump(exclude_unset=True)
        if "name" in updates and updates["name"] is not None:
            new_name = updates["name"].strip()
            clash = db.scalar(
                select(Service).where(Service.name == new_name, Service.id != service_id)
            )
            if clash is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Another service already uses this name",
                )
            row.name = new_name
        if "description" in updates and updates["description"] is not None:
            row.description = updates["description"].strip()
        if "duration_minutes" in updates and updates["duration_minutes"] is not None:
            row.duration_minutes = updates["duration_minutes"]
        if "price_npr" in updates and updates["price_npr"] is not None:
            row.price_npr = updates["price_npr"]
        if "is_active" in updates and updates["is_active"] is not None:
            row.is_active = updates["is_active"]

        db.commit()
        db.refresh(row)
        return ServiceOut.model_validate(row)

    @app.get("/admin/hours", response_model=list[WorkingHoursOut], tags=["admin"])
    def admin_get_hours(
        _admin: AdminUser = Depends(get_current_admin),
        db: Session = Depends(get_db),
    ) -> list[WorkingHoursOut]:
        rows = db.scalars(
            select(WorkingHours).order_by(WorkingHours.weekday.asc())
        ).all()
        return [WorkingHoursOut.model_validate(r) for r in rows]

    @app.put("/admin/hours", response_model=list[WorkingHoursOut], tags=["admin"])
    def admin_update_hours(
        payload: HoursUpdateRequest,
        _admin: AdminUser = Depends(get_current_admin),
        db: Session = Depends(get_db),
    ) -> list[WorkingHoursOut]:
        for item in payload.hours:
            row = db.scalar(
                select(WorkingHours).where(WorkingHours.weekday == item.weekday)
            )
            if row is None:
                row = WorkingHours(weekday=item.weekday)
                db.add(row)
            row.is_closed = item.is_closed
            if item.is_closed:
                row.open_time = None
                row.close_time = None
                row.break_start = None
                row.break_end = None
            else:
                row.open_time = item.open_time
                row.close_time = item.close_time
                row.break_start = item.break_start
                row.break_end = item.break_end
        db.commit()
        rows = db.scalars(
            select(WorkingHours).order_by(WorkingHours.weekday.asc())
        ).all()
        return [WorkingHoursOut.model_validate(r) for r in rows]

    return app


app = create_app()
