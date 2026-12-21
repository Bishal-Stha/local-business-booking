import React, { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";

const DAY_NAMES = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function pythonWeekday(jsDay) {
  // JS: 0=Sun..6=Sat -> Python: 0=Mon..5=Sat, 6=Sun
  return (jsDay + 6) % 7;
}

function buildNext14Days(todayIso) {
  const [y, m, d] = todayIso.split("-").map(Number);
  const days = [];
  for (let i = 0; i < 14; i += 1) {
    const dt = new Date(Date.UTC(y, m - 1, d + i));
    const iso = dt.toISOString().slice(0, 10);
    days.push({
      iso,
      weekdayLabel: DAY_NAMES[dt.getUTCDay()],
      dayNum: dt.getUTCDate(),
      monthLabel: MONTH_NAMES[dt.getUTCMonth()],
      pyWeekday: pythonWeekday(dt.getUTCDay()),
      isToday: i === 0,
    });
  }
  return days;
}

function formatReadableDate(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return `${DAY_NAMES[dt.getUTCDay()]}, ${d} ${MONTH_NAMES[dt.getUTCMonth()]} ${y}`;
}

export default function CustomerBooking({ business, services, offlineDemo = false }) {
  const [selectedService, setSelectedService] = useState(null);
  const [selectedDate, setSelectedDate] = useState("");
  const [availability, setAvailability] = useState(null);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [selectedSlot, setSelectedSlot] = useState(null);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [confirmed, setConfirmed] = useState(null);

  const next14Days = useMemo(
    () => (business ? buildNext14Days(business.today_local) : []),
    [business]
  );

  const closedWeekdays = useMemo(() => {
    const set = new Set();
    if (business?.working_hours) {
      for (const h of business.working_hours) {
        if (h.is_closed) set.add(h.weekday);
      }
    }
    return set;
  }, [business]);

  const blockedSet = useMemo(() => new Set(business?.blocked_dates || []), [business]);

  const currentStep = confirmed
    ? 5
    : selectedSlot
    ? 4
    : selectedDate
    ? 3
    : selectedService
    ? 2
    : 1;

  async function fetchSlots(serviceId, dateIso) {
    setLoadingSlots(true);
    setError("");
    if (offlineDemo) {
      const [y, m, d] = dateIso.split("-").map(Number);
      const dt = new Date(Date.UTC(y, m - 1, d));
      const pyWd = pythonWeekday(dt.getUTCDay());
      if (closedWeekdays.has(pyWd)) {
        setAvailability({ is_closed: true, is_blocked: false, slots: [] });
      } else {
        const sampleTimes = [
          { label: "09:30 AM", utcHour: "03:45:00Z" },
          { label: "10:30 AM", utcHour: "04:45:00Z" },
          { label: "11:30 AM", utcHour: "05:45:00Z" },
          { label: "01:30 PM", utcHour: "07:45:00Z" },
          { label: "03:00 PM", utcHour: "09:15:00Z" },
          { label: "04:30 PM", utcHour: "10:45:00Z" },
        ];
        setAvailability({
          is_closed: false,
          is_blocked: false,
          slots: sampleTimes.map((t) => ({
            label: t.label,
            start_at_utc: `${dateIso}T${t.utcHour}`,
          })),
        });
      }
      setLoadingSlots(false);
      return;
    }
    try {
      const data = await api.getAvailability(serviceId, dateIso);
      setAvailability(data);
    } catch (err) {
      setError(err.message);
      setAvailability(null);
    } finally {
      setLoadingSlots(false);
    }
  }

  useEffect(() => {
    if (selectedService && selectedDate) {
      fetchSlots(selectedService.id, selectedDate);
    }
  }, [selectedService, selectedDate]);

  function handlePickService(svc) {
    setSelectedService(svc);
    setSelectedSlot(null);
    setError("");
    if (!selectedDate && next14Days.length > 0) {
      const firstOpen = next14Days.find(
        (d) => !closedWeekdays.has(d.pyWeekday) && !blockedSet.has(d.iso)
      );
      if (firstOpen) setSelectedDate(firstOpen.iso);
    }
  }

  function handlePickDate(iso) {
    setSelectedDate(iso);
    setSelectedSlot(null);
    setError("");
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (!selectedService || !selectedSlot) return;
    setSubmitting(true);
    setError("");
    if (offlineDemo) {
      setConfirmed({
        reference_code: "OFFLINE-PREVIEW",
        customer_name: name.trim(),
        service_name: selectedService.name,
        duration_minutes: selectedService.duration_minutes,
        date_local: selectedDate,
        time_label: selectedSlot.label,
        price_npr: selectedService.price_npr,
        whatsapp_url: null,
      });
      setSubmitting(false);
      return;
    }
    try {
      const booking = await api.createBooking({
        service_id: selectedService.id,
        start_at_utc: selectedSlot.start_at_utc,
        customer_name: name.trim(),
        customer_phone: phone.trim(),
        notes: notes.trim(),
      });
      setConfirmed(booking);
    } catch (err) {
      setError(err.message);
      if (err.status === 409) {
        setSelectedSlot(null);
        await fetchSlots(selectedService.id, selectedDate);
      }
    } finally {
      setSubmitting(false);
    }
  }

  function resetAll() {
    setConfirmed(null);
    setSelectedSlot(null);
    setSelectedDate("");
    setSelectedService(null);
    setAvailability(null);
    setName("");
    setPhone("");
    setNotes("");
    setError("");
  }

  if (confirmed) {
    return (
      <section className="card confirmation-card">
        <div className="confirm-badge">Booking confirmed</div>
        <h2>You are all set, {confirmed.customer_name}!</h2>
        <p className="muted">
          Show or share this booking reference on WhatsApp to confirm with the shop.
        </p>

        <div className="summary-list">
          <div className="summary-row">
            <span>Reference</span>
            <strong>{confirmed.reference_code}</strong>
          </div>
          <div className="summary-row">
            <span>Service</span>
            <strong>
              {confirmed.service_name} ({confirmed.duration_minutes} min)
            </strong>
          </div>
          <div className="summary-row">
            <span>Date</span>
            <strong>{formatReadableDate(confirmed.date_local)}</strong>
          </div>
          <div className="summary-row">
            <span>Time</span>
            <strong>{confirmed.time_label} (Asia/Kathmandu)</strong>
          </div>
          <div className="summary-row">
            <span>Price</span>
            <strong>NPR {confirmed.price_npr}</strong>
          </div>
        </div>

        {confirmed.whatsapp_url && (
          <a
            className="btn btn-whatsapp btn-block"
            href={confirmed.whatsapp_url}
            target="_blank"
            rel="noopener noreferrer"
          >
            Confirm on WhatsApp
          </a>
        )}
        <p className="micro-note">
          Demo note: WhatsApp link points to placeholder number{" "}
          <code>{business?.whatsapp_number || "9779800000000"}</code>.
        </p>

        <button className="btn btn-secondary btn-block" type="button" onClick={resetAll}>
          Book another appointment
        </button>
      </section>
    );
  }

  return (
    <div className="booking-flow">
      <div className="stepper" aria-label="Booking progress">
        {[
          { n: 1, label: "Service" },
          { n: 2, label: "Date" },
          { n: 3, label: "Time" },
          { n: 4, label: "Details" },
        ].map((step) => (
          <div
            key={step.n}
            className={`step-item ${currentStep >= step.n ? "active" : ""} ${
              currentStep === step.n ? "current" : ""
            }`}
          >
            <span className="step-dot">{step.n}</span>
            <span className="step-label">{step.label}</span>
          </div>
        ))}
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {/* Step 1: Service Picker */}
      <section className="card">
        <div className="card-head">
          <h2>1. Choose a service</h2>
          <span className="muted small">No account needed</span>
        </div>
        <div className="service-grid">
          {services.map((svc) => {
            const active = selectedService?.id === svc.id;
            return (
              <button
                key={svc.id}
                type="button"
                className={`service-card ${active ? "selected" : ""}`}
                onClick={() => handlePickService(svc)}
              >
                <div className="service-top">
                  <span className="service-name">{svc.name}</span>
                  <span className="service-price">NPR {svc.price_npr}</span>
                </div>
                {svc.description && <p className="service-desc">{svc.description}</p>}
                <span className="service-meta">{svc.duration_minutes} mins</span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Step 2: Next-14-day Date Picker */}
      {selectedService && (
        <section className="card">
          <div className="card-head">
            <h2>2. Pick a date</h2>
            <span className="muted small">Next 14 days · NPT</span>
          </div>
          <div className="date-strip">
            {next14Days.map((d) => {
              const isClosed = closedWeekdays.has(d.pyWeekday);
              const isBlocked = blockedSet.has(d.iso);
              const unavailable = isClosed || isBlocked;
              const active = selectedDate === d.iso;
              return (
                <button
                  key={d.iso}
                  type="button"
                  className={`date-pill ${active ? "selected" : ""} ${
                    unavailable ? "unavailable" : ""
                  }`}
                  onClick={() => handlePickDate(d.iso)}
                >
                  <span className="date-wd">{d.isToday ? "Today" : d.weekdayLabel}</span>
                  <span className="date-num">{d.dayNum}</span>
                  <span className="date-mo">
                    {isClosed ? "Closed" : isBlocked ? "Off" : d.monthLabel}
                  </span>
                </button>
              );
            })}
          </div>
        </section>
      )}

      {/* Step 3: Available Slot Grid */}
      {selectedService && selectedDate && (
        <section className="card">
          <div className="card-head">
            <h2>3. Choose a time</h2>
            <span className="muted small">{formatReadableDate(selectedDate)}</span>
          </div>

          {loadingSlots ? (
            <p className="muted">Checking available slots...</p>
          ) : availability?.is_blocked ? (
            <div className="empty-box">
              This date is blocked: <strong>{availability.block_reason || "Closed"}</strong>. Please
              pick another day.
            </div>
          ) : availability?.is_closed ? (
            <div className="empty-box">
              Closed on this day (Saturday off). Please pick another day.
            </div>
          ) : !availability || availability.slots.length === 0 ? (
            <div className="empty-box">
              No remaining slots on this date. Please choose another day.
            </div>
          ) : (
            <div className="slot-grid">
              {availability.slots.map((slot) => {
                const active = selectedSlot?.start_at_utc === slot.start_at_utc;
                return (
                  <button
                    key={slot.start_at_utc}
                    type="button"
                    className={`slot-btn ${active ? "selected" : ""}`}
                    onClick={() => {
                      setSelectedSlot(slot);
                      setError("");
                    }}
                  >
                    {slot.label}
                  </button>
                );
              })}
            </div>
          )}
        </section>
      )}

      {/* Step 4: Customer Details */}
      {selectedService && selectedDate && selectedSlot && (
        <section className="card">
          <div className="card-head">
            <h2>4. Your details</h2>
            <span className="pill-summary">
              {selectedSlot.label} · {selectedService.duration_minutes}m
            </span>
          </div>

          <form className="form" onSubmit={handleSubmit}>
            <label className="field">
              <span>Full name</span>
              <input
                type="text"
                required
                minLength={2}
                placeholder="e.g. Sita Sharma"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>

            <label className="field">
              <span>Phone / WhatsApp number</span>
              <input
                type="tel"
                required
                placeholder="e.g. 9800001234 or +977 9800001234"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            </label>

            <label className="field">
              <span>Note (optional)</span>
              <input
                type="text"
                maxLength={200}
                placeholder="Any style preference"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </label>

            <button className="btn btn-primary btn-block" type="submit" disabled={submitting}>
              {submitting ? "Booking..." : `Confirm booking · NPR ${selectedService.price_npr}`}
            </button>
          </form>
        </section>
      )}
    </div>
  );
}
