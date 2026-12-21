import { demoBackend } from "./demoBackend.js";

const CONFIGURED_API_URL = (
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_API_BASE_URL ||
  ""
).trim();

const API_BASE = (CONFIGURED_API_URL || "/api").replace(/\/$/, "");

function isLocalhostHost() {
  if (typeof window === "undefined") return true;
  const host = window.location.hostname;
  return host === "localhost" || host === "127.0.0.1" || host === "::1";
}

let demoMode = !CONFIGURED_API_URL && !isLocalhostHost();
const demoListeners = new Set();

function activateDemoMode() {
  if (!demoMode) {
    demoMode = true;
    for (const cb of demoListeners) {
      cb(true);
    }
  }
}

export function isDemoMode() {
  return demoMode;
}

export function subscribeDemoMode(cb) {
  demoListeners.add(cb);
  return () => demoListeners.delete(cb);
}

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });

  if (res.status === 204) {
    return null;
  }

  const contentType = res.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    const err = new Error(
      "Booking API is not connected (received non-JSON response)."
    );
    err.isNetworkFallback = true;
    throw err;
  }

  let data;
  try {
    data = await res.json();
  } catch {
    const err = new Error("Booking API returned invalid JSON.");
    err.isNetworkFallback = true;
    throw err;
  }

  if (!res.ok) {
    const message =
      (data && typeof data.detail === "string" && data.detail) ||
      (data && Array.isArray(data.detail) && data.detail[0]?.msg) ||
      `Request failed (${res.status})`;
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }

  if (data === null || data === undefined) {
    throw new Error("Booking API returned an empty response.");
  }

  return data;
}

async function withDemoFallback(liveFn, demoFn) {
  if (demoMode) {
    return demoFn();
  }
  try {
    return await liveFn();
  } catch (err) {
    // Only auto-fallback when VITE_API_URL is unset and the error is a network/proxy failure
    const isNetworkErr =
      err?.isNetworkFallback ||
      err?.name === "TypeError" ||
      (typeof err?.message === "string" && /failed to fetch|networkerror|load failed/i.test(err.message));

    if (!CONFIGURED_API_URL && isNetworkErr) {
      activateDemoMode();
      return demoFn();
    }
    throw err;
  }
}

function authHeader(token) {
  return { Authorization: `Bearer ${token}` };
}

export const api = {
  getBusiness: () =>
    withDemoFallback(
      () => request("/business"),
      () => demoBackend.getBusiness()
    ),
  getServices: () =>
    withDemoFallback(
      () => request("/services"),
      () => demoBackend.getServices()
    ),
  getAvailability: (serviceId, dateIso) =>
    withDemoFallback(
      () => request(`/availability?service_id=${serviceId}&date=${encodeURIComponent(dateIso)}`),
      () => demoBackend.getAvailability(serviceId, dateIso)
    ),
  createBooking: (payload) =>
    withDemoFallback(
      () => request("/bookings", { method: "POST", body: JSON.stringify(payload) }),
      () => demoBackend.createBooking(payload)
    ),

  adminLogin: (email, password) =>
    withDemoFallback(
      () => request("/admin/login", { method: "POST", body: JSON.stringify({ email, password }) }),
      () => demoBackend.adminLogin(email, password)
    ),
  adminListBookings: (token, dateIso = "") =>
    withDemoFallback(
      () =>
        request(`/admin/bookings${dateIso ? `?date=${encodeURIComponent(dateIso)}` : ""}`, {
          headers: authHeader(token),
        }),
      () => demoBackend.adminListBookings(token, dateIso)
    ),
  adminCancelBooking: (token, bookingId) =>
    withDemoFallback(
      () =>
        request(`/admin/bookings/${bookingId}/cancel`, {
          method: "PATCH",
          headers: authHeader(token),
        }),
      () => demoBackend.adminCancelBooking(token, bookingId)
    ),
  adminListBlocks: (token) =>
    withDemoFallback(
      () => request("/admin/blocks", { headers: authHeader(token) }),
      () => demoBackend.adminListBlocks(token)
    ),
  adminCreateBlock: (token, payload) =>
    withDemoFallback(
      () =>
        request("/admin/blocks", {
          method: "POST",
          headers: authHeader(token),
          body: JSON.stringify(payload),
        }),
      () => demoBackend.adminCreateBlock(token, payload)
    ),
  adminDeleteBlock: (token, blockId) =>
    withDemoFallback(
      () =>
        request(`/admin/blocks/${blockId}`, {
          method: "DELETE",
          headers: authHeader(token),
        }),
      () => demoBackend.adminDeleteBlock(token, blockId)
    ),
  adminListServices: (token) =>
    withDemoFallback(
      () => request("/admin/services", { headers: authHeader(token) }),
      () => demoBackend.adminListServices(token)
    ),
  adminCreateService: (token, payload) =>
    withDemoFallback(
      () =>
        request("/admin/services", {
          method: "POST",
          headers: authHeader(token),
          body: JSON.stringify(payload),
        }),
      () => demoBackend.adminCreateService(token, payload)
    ),
  adminUpdateService: (token, serviceId, payload) =>
    withDemoFallback(
      () =>
        request(`/admin/services/${serviceId}`, {
          method: "PATCH",
          headers: authHeader(token),
          body: JSON.stringify(payload),
        }),
      () => demoBackend.adminUpdateService(token, serviceId, payload)
    ),
};
