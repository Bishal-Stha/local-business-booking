const API_BASE = (
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_API_BASE_URL ||
  "/api"
).replace(/\/$/, "");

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
    throw new Error(
      "Booking API is not connected (received non-JSON response). Set VITE_API_URL or run the backend locally."
    );
  }

  let data;
  try {
    data = await res.json();
  } catch {
    throw new Error(
      "Booking API is not connected (received non-JSON response). Set VITE_API_URL or run the backend locally."
    );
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

function authHeader(token) {
  return { Authorization: `Bearer ${token}` };
}

export const api = {
  getBusiness: () => request("/business"),
  getServices: () => request("/services"),
  getAvailability: (serviceId, dateIso) =>
    request(`/availability?service_id=${serviceId}&date=${encodeURIComponent(dateIso)}`),
  createBooking: (payload) =>
    request("/bookings", { method: "POST", body: JSON.stringify(payload) }),

  adminLogin: (email, password) =>
    request("/admin/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  adminListBookings: (token, dateIso = "") =>
    request(`/admin/bookings${dateIso ? `?date=${encodeURIComponent(dateIso)}` : ""}`, {
      headers: authHeader(token),
    }),
  adminCancelBooking: (token, bookingId) =>
    request(`/admin/bookings/${bookingId}/cancel`, {
      method: "PATCH",
      headers: authHeader(token),
    }),
  adminListBlocks: (token) => request("/admin/blocks", { headers: authHeader(token) }),
  adminCreateBlock: (token, payload) =>
    request("/admin/blocks", {
      method: "POST",
      headers: authHeader(token),
      body: JSON.stringify(payload),
    }),
  adminDeleteBlock: (token, blockId) =>
    request(`/admin/blocks/${blockId}`, {
      method: "DELETE",
      headers: authHeader(token),
    }),
  adminListServices: (token) => request("/admin/services", { headers: authHeader(token) }),
  adminCreateService: (token, payload) =>
    request("/admin/services", {
      method: "POST",
      headers: authHeader(token),
      body: JSON.stringify(payload),
    }),
  adminUpdateService: (token, serviceId, payload) =>
    request(`/admin/services/${serviceId}`, {
      method: "PATCH",
      headers: authHeader(token),
      body: JSON.stringify(payload),
    }),
};
