/**
 * Local Browser Storage demo backend for Sample Itahari Salon & Grooming.
 * Activated automatically when no live API is configured/reachable so the
 * frontend works seamlessly out of the box on static hosts like Vercel.
 */

const STORAGE_KEY = "lbb_demo_state_v1";
const DEMO_ADMIN_EMAIL = "admin@example.com";
const DEMO_ADMIN_PASSWORD = "AdminDemo123!";
const DEMO_ADMIN_TOKEN = "demo-admin-jwt-token";
const NPT_OFFSET_MINUTES = 5 * 60 + 45;
const NPT_OFFSET_MS = NPT_OFFSET_MINUTES * 60 * 1000;

function kathmanduNowParts() {
  const nowMs = Date.now();
  const npt = new Date(nowMs + NPT_OFFSET_MS);
  return {
    nowMs,
    dateIso: npt.toISOString().slice(0, 10),
    minutesOfDay: npt.getUTCHours() * 60 + npt.getUTCMinutes(),
  };
}

function parseDateIso(dateIso) {
  const [y, m, d] = dateIso.split("-").map(Number);
  return { y, m, d };
}

function pythonWeekdayForDateIso(dateIso) {
  const { y, m, d } = parseDateIso(dateIso);
  const jsDay = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
  return (jsDay + 6) % 7;
}

function localTimeToUtcIso(dateIso, minutesOfDay) {
  const { y, m, d } = parseDateIso(dateIso);
  const utcMs = Date.UTC(y, m - 1, d, 0, minutesOfDay, 0) - NPT_OFFSET_MS;
  return new Date(utcMs).toISOString();
}

function utcIsoToLocalParts(utcIso) {
  const ms = Date.parse(utcIso);
  const npt = new Date(ms + NPT_OFFSET_MS);
  const dateLocal = npt.toISOString().slice(0, 10);
  const hour24 = npt.getUTCHours();
  const minute = npt.getUTCMinutes();
  const hour12 = hour24 % 12 || 12;
  const suffix = hour24 < 12 ? "AM" : "PM";
  const timeLabel = `${hour12}:${String(minute).padStart(2, "0")} ${suffix}`;
  const hhmm = `${String(hour24).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
  return { ms, dateLocal, timeLabel, hhmm };
}

function formatMinutesLabel(minutesOfDay) {
  const hour24 = Math.floor(minutesOfDay / 60);
  const minute = minutesOfDay % 60;
  const hour12 = hour24 % 12 || 12;
  const suffix = hour24 < 12 ? "AM" : "PM";
  return `${hour12}:${String(minute).padStart(2, "0")} ${suffix}`;
}

function formatMinutesHHMM(minutesOfDay) {
  const hour24 = Math.floor(minutesOfDay / 60);
  const minute = minutesOfDay % 60;
  return `${String(hour24).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}

function parseHHMM(hhmm) {
  if (!hhmm) return null;
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

function defaultWorkingHours() {
  return [0, 1, 2, 3, 4, 5, 6].map((weekday) =>
    weekday === 5
      ? {
          weekday,
          is_closed: true,
          open_time: null,
          close_time: null,
          break_start: null,
          break_end: null,
        }
      : {
          weekday,
          is_closed: false,
          open_time: "10:00",
          close_time: "19:00",
          break_start: "13:00",
          break_end: "14:00",
        }
  );
}

function defaultServices() {
  return [
    {
      id: 1,
      name: "Classic Haircut",
      description: "Tailored cut with quick rinse and tidy finish.",
      duration_minutes: 30,
      price_npr: 300,
      is_active: true,
    },
    {
      id: 2,
      name: "Beard Trim & Shape",
      description: "Clean line-up, trim, and hot towel finish.",
      duration_minutes: 20,
      price_npr: 200,
      is_active: true,
    },
    {
      id: 3,
      name: "Haircut + Beard Combo",
      description: "Full haircut paired with beard shaping.",
      duration_minutes: 45,
      price_npr: 450,
      is_active: true,
    },
    {
      id: 4,
      name: "Hair Wash & Styling",
      description: "Shampoo wash, blow-dry, and everyday styling.",
      duration_minutes: 30,
      price_npr: 350,
      is_active: true,
    },
  ];
}

function buildInitialState() {
  const { dateIso } = kathmanduNowParts();
  // Seed one sample booking on the next open day so the Owner panel looks realistic
  const [y, m, d] = dateIso.split("-").map(Number);
  let sampleDate = dateIso;
  for (let i = 1; i <= 3; i += 1) {
    const candidate = new Date(Date.UTC(y, m - 1, d + i)).toISOString().slice(0, 10);
    if (pythonWeekdayForDateIso(candidate) !== 5) {
      sampleDate = candidate;
      break;
    }
  }
  const sampleStartUtc = localTimeToUtcIso(sampleDate, 10 * 60 + 30);
  const sampleEndUtc = localTimeToUtcIso(sampleDate, 11 * 60);

  return {
    business: {
      name: "Sample Itahari Salon & Grooming",
      tagline: "Walk-in & appointment grooming · Itahari-6, Sunsari",
      address: "Itahari-6, Sunsari · Sample Prototype",
      timezone: "Asia/Kathmandu",
      whatsapp_number: "9779800000000",
      buffer_minutes: 10,
      slot_step_minutes: 15,
      is_sample: true,
    },
    working_hours: defaultWorkingHours(),
    services: defaultServices(),
    blocks: [],
    bookings: [
      {
        id: 1,
        reference_code: "ITR-1001",
        resource_id: "default",
        service_id: 1,
        service_name: "Classic Haircut",
        duration_minutes: 30,
        price_npr: 300,
        customer_name: "Aarav Karki",
        customer_phone: "9800001122",
        notes: "Demo sample booking",
        start_at_utc: sampleStartUtc,
        end_at_utc: sampleEndUtc,
        date_local: sampleDate,
        time_label: "10:30 AM",
        status: "confirmed",
        created_at_utc: new Date().toISOString(),
        cancelled_at_utc: null,
      },
    ],
    nextIds: {
      service: 5,
      block: 1,
      booking: 2,
    },
  };
}

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      const initial = buildInitialState();
      localStorage.setItem(STORAGE_KEY, JSON.stringify(initial));
      return initial;
    }
    const parsed = JSON.parse(raw);
    if (!parsed || !parsed.business || !Array.isArray(parsed.services)) {
      const initial = buildInitialState();
      localStorage.setItem(STORAGE_KEY, JSON.stringify(initial));
      return initial;
    }
    return parsed;
  } catch {
    return buildInitialState();
  }
}

function saveState(state) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota errors in restricted browsing modes
  }
}

function apiError(message, status = 400) {
  const err = new Error(message);
  err.status = status;
  return err;
}

function requireAdmin(token) {
  if (!token || token !== DEMO_ADMIN_TOKEN) {
    throw apiError("Not authenticated. Please sign in again.", 401);
  }
}

function sanitizePhone(phone) {
  const cleaned = String(phone || "").trim();
  if (!cleaned || !/^[+\d\s()\-]+$/.test(cleaned)) {
    throw apiError("Phone number may only contain digits, spaces, +, -, or parentheses", 422);
  }
  const digits = cleaned.replace(/\D+/g, "");
  if (digits.length < 10 || digits.length > 15) {
    throw apiError("Phone number must contain between 10 and 15 digits", 422);
  }
  return cleaned;
}

function buildWhatsappUrl({
  whatsappNumber,
  businessName,
  referenceCode,
  serviceName,
  dateLabel,
  timeLabel,
  customerName,
  customerPhone,
}) {
  const target = String(whatsappNumber || "9779800000000").replace(/\D+/g, "");
  const message =
    `Hello ${businessName}, I just booked an appointment.\n` +
    `Ref: ${referenceCode}\n` +
    `Service: ${serviceName}\n` +
    `Date: ${dateLabel}\n` +
    `Time: ${timeLabel} (Asia/Kathmandu)\n` +
    `Name: ${customerName}\n` +
    `Phone: ${customerPhone}\n` +
    `(Sample booking demo)`;
  return `https://wa.me/${target}?text=${encodeURIComponent(message)}`;
}

function computeSlotsForDate(state, service, dateIso) {
  const block = state.blocks.find((b) => b.blocked_date === dateIso);
  if (block) {
    return {
      service_id: service.id,
      service_name: service.name,
      duration_minutes: service.duration_minutes,
      date: dateIso,
      timezone: state.business.timezone,
      is_closed: false,
      is_blocked: true,
      block_reason: block.reason,
      slots: [],
    };
  }

  const pyWd = pythonWeekdayForDateIso(dateIso);
  const hours = state.working_hours.find((h) => h.weekday === pyWd);
  if (!hours || hours.is_closed) {
    return {
      service_id: service.id,
      service_name: service.name,
      duration_minutes: service.duration_minutes,
      date: dateIso,
      timezone: state.business.timezone,
      is_closed: true,
      is_blocked: false,
      block_reason: null,
      slots: [],
    };
  }

  const openMin = parseHHMM(hours.open_time);
  const closeMin = parseHHMM(hours.close_time);
  const breakStartMin = parseHHMM(hours.break_start);
  const breakEndMin = parseHHMM(hours.break_end);
  const stepMin = state.business.slot_step_minutes || 15;
  const bufferMs = (state.business.buffer_minutes || 10) * 60 * 1000;
  const durationMin = service.duration_minutes;

  const { nowMs, dateIso: todayIso } = kathmanduNowParts();
  const isToday = dateIso === todayIso;

  const confirmedBookings = state.bookings
    .filter((b) => b.status === "confirmed")
    .map((b) => ({
      startMs: Date.parse(b.start_at_utc),
      endMs: Date.parse(b.end_at_utc),
    }));

  const slots = [];
  for (let startMin = openMin; startMin + durationMin <= closeMin; startMin += stepMin) {
    const endMin = startMin + durationMin;

    // Skip slots overlapping the lunch break window
    if (
      breakStartMin !== null &&
      breakEndMin !== null &&
      startMin < breakEndMin &&
      endMin > breakStartMin
    ) {
      continue;
    }

    const startUtcIso = localTimeToUtcIso(dateIso, startMin);
    const endUtcIso = localTimeToUtcIso(dateIso, endMin);
    const startMs = Date.parse(startUtcIso);
    const endMs = Date.parse(endUtcIso);

    if (isToday && startMs <= nowMs) {
      continue;
    }

    const hasConflict = confirmedBookings.some(
      (bk) => startMs < bk.endMs + bufferMs && endMs + bufferMs > bk.startMs
    );
    if (hasConflict) {
      continue;
    }

    slots.push({
      start_at_utc: startUtcIso,
      end_at_utc: endUtcIso,
      start_local: formatMinutesHHMM(startMin),
      end_local: formatMinutesHHMM(endMin),
      label: formatMinutesLabel(startMin),
    });
  }

  return {
    service_id: service.id,
    service_name: service.name,
    duration_minutes: service.duration_minutes,
    date: dateIso,
    timezone: state.business.timezone,
    is_closed: false,
    is_blocked: false,
    block_reason: null,
    slots,
  };
}

export const demoBackend = {
  async getBusiness() {
    const state = loadState();
    const { dateIso } = kathmanduNowParts();
    return {
      ...state.business,
      today_local: dateIso,
      working_hours: state.working_hours,
      blocked_dates: state.blocks.map((b) => b.blocked_date).sort(),
    };
  },

  async getServices() {
    const state = loadState();
    return state.services.filter((s) => s.is_active);
  },

  async getAvailability(serviceId, dateIso) {
    const state = loadState();
    const service = state.services.find((s) => s.id === Number(serviceId) && s.is_active);
    if (!service) {
      throw apiError("Service not found.", 404);
    }
    return computeSlotsForDate(state, service, dateIso);
  },

  async createBooking(payload) {
    const state = loadState();
    const service = state.services.find((s) => s.id === Number(payload.service_id) && s.is_active);
    if (!service) {
      throw apiError("Selected service is not available.", 404);
    }

    const customerName = String(payload.customer_name || "").trim();
    if (customerName.length < 2) {
      throw apiError("Customer name must be at least 2 characters.", 422);
    }
    const customerPhone = sanitizePhone(payload.customer_phone);

    const startMs = Date.parse(payload.start_at_utc);
    if (Number.isNaN(startMs)) {
      throw apiError("Invalid slot timestamp.", 422);
    }
    const endMs = startMs + service.duration_minutes * 60 * 1000;
    const endUtcIso = new Date(endMs).toISOString();
    const { dateLocal, timeLabel } = utcIsoToLocalParts(payload.start_at_utc);

    // Re-check availability & double-booking buffer
    const avail = computeSlotsForDate(state, service, dateLocal);
    const matchingSlot = avail.slots.find(
      (s) => Date.parse(s.start_at_utc) === startMs
    );
    if (!matchingSlot) {
      throw apiError("This slot was just taken. Please pick another time.", 409);
    }

    const id = state.nextIds.booking++;
    const referenceCode = `ITR-${1000 + id}`;
    const whatsappUrl = buildWhatsappUrl({
      whatsappNumber: state.business.whatsapp_number,
      businessName: state.business.name,
      referenceCode,
      serviceName: service.name,
      dateLabel: dateLocal,
      timeLabel,
      customerName,
      customerPhone,
    });

    const booking = {
      id,
      reference_code: referenceCode,
      resource_id: "default",
      service_id: service.id,
      service_name: service.name,
      duration_minutes: service.duration_minutes,
      price_npr: service.price_npr,
      customer_name: customerName,
      customer_phone: customerPhone,
      notes: String(payload.notes || "").trim(),
      start_at_utc: matchingSlot.start_at_utc,
      end_at_utc: endUtcIso,
      date_local: dateLocal,
      time_label: timeLabel,
      status: "confirmed",
      created_at_utc: new Date().toISOString(),
      cancelled_at_utc: null,
      whatsapp_url: whatsappUrl,
    };

    state.bookings.unshift(booking);
    saveState(state);
    return booking;
  },

  async adminLogin(email, password) {
    if (
      String(email || "").trim().toLowerCase() !== DEMO_ADMIN_EMAIL ||
      String(password || "") !== DEMO_ADMIN_PASSWORD
    ) {
      throw apiError("Invalid email or password. Try admin@example.com / AdminDemo123!", 401);
    }
    return {
      access_token: DEMO_ADMIN_TOKEN,
      token_type: "bearer",
      admin: {
        email: DEMO_ADMIN_EMAIL,
        full_name: "Sample Shop Owner",
      },
    };
  },

  async adminListBookings(token, dateIso = "") {
    requireAdmin(token);
    const state = loadState();
    const rows = dateIso
      ? state.bookings.filter((b) => b.date_local === dateIso)
      : state.bookings;
    return [...rows].sort((a, b) => Date.parse(b.start_at_utc) - Date.parse(a.start_at_utc));
  },

  async adminCancelBooking(token, bookingId) {
    requireAdmin(token);
    const state = loadState();
    const bk = state.bookings.find((b) => b.id === Number(bookingId));
    if (!bk) {
      throw apiError("Booking not found.", 404);
    }
    bk.status = "cancelled";
    bk.cancelled_at_utc = new Date().toISOString();
    saveState(state);
    return bk;
  },

  async adminListBlocks(token) {
    requireAdmin(token);
    const state = loadState();
    return [...state.blocks].sort((a, b) => a.blocked_date.localeCompare(b.blocked_date));
  },

  async adminCreateBlock(token, payload) {
    requireAdmin(token);
    const state = loadState();
    const dateIso = String(payload.blocked_date || "").trim();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dateIso)) {
      throw apiError("Invalid date format.", 422);
    }
    if (state.blocks.some((b) => b.blocked_date === dateIso)) {
      throw apiError("This date is already blocked.", 409);
    }
    const block = {
      id: state.nextIds.block++,
      blocked_date: dateIso,
      reason: String(payload.reason || "Holiday / Closed").trim() || "Holiday / Closed",
      created_at_utc: new Date().toISOString(),
    };
    state.blocks.push(block);
    saveState(state);
    return block;
  },

  async adminDeleteBlock(token, blockId) {
    requireAdmin(token);
    const state = loadState();
    state.blocks = state.blocks.filter((b) => b.id !== Number(blockId));
    saveState(state);
    return null;
  },

  async adminListServices(token) {
    requireAdmin(token);
    const state = loadState();
    return [...state.services];
  },

  async adminCreateService(token, payload) {
    requireAdmin(token);
    const state = loadState();
    const name = String(payload.name || "").trim();
    if (name.length < 2) {
      throw apiError("Service name must be at least 2 characters.", 422);
    }
    const svc = {
      id: state.nextIds.service++,
      name,
      description: String(payload.description || "").trim(),
      duration_minutes: Math.max(5, Math.min(480, Number(payload.duration_minutes) || 30)),
      price_npr: Math.max(0, Number(payload.price_npr) || 0),
      is_active: payload.is_active !== false,
    };
    state.services.push(svc);
    saveState(state);
    return svc;
  },

  async adminUpdateService(token, serviceId, payload) {
    requireAdmin(token);
    const state = loadState();
    const svc = state.services.find((s) => s.id === Number(serviceId));
    if (!svc) {
      throw apiError("Service not found.", 404);
    }
    if (payload.name !== undefined) svc.name = String(payload.name).trim();
    if (payload.description !== undefined) svc.description = String(payload.description).trim();
    if (payload.duration_minutes !== undefined) svc.duration_minutes = Number(payload.duration_minutes);
    if (payload.price_npr !== undefined) svc.price_npr = Number(payload.price_npr);
    if (payload.is_active !== undefined) svc.is_active = Boolean(payload.is_active);
    saveState(state);
    return svc;
  },
};
