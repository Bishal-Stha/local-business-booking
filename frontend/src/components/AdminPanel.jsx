import React, { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";

const STORAGE_KEY = "lbb_admin_token";

export default function AdminPanel({ onDataChanged, demoMode = false }) {
  const [token, setToken] = useState(() => sessionStorage.getItem(STORAGE_KEY) || "");
  const [adminEmail, setAdminEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loggingIn, setLoggingIn] = useState(false);

  const [tab, setTab] = useState("bookings");
  const [bookings, setBookings] = useState([]);
  const [blocks, setBlocks] = useState([]);
  const [services, setServices] = useState([]);
  const [dateFilter, setDateFilter] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const [blockDate, setBlockDate] = useState("");
  const [blockReason, setBlockReason] = useState("");

  const [newSvcName, setNewSvcName] = useState("");
  const [newSvcDesc, setNewSvcDesc] = useState("");
  const [newSvcDuration, setNewSvcDuration] = useState("30");
  const [newSvcPrice, setNewSvcPrice] = useState("300");

  const handleLogout = useCallback(() => {
    sessionStorage.removeItem(STORAGE_KEY);
    setToken("");
    setBookings([]);
    setBlocks([]);
    setServices([]);
  }, []);

  const loadAll = useCallback(
    async (activeToken, filterDate = dateFilter) => {
      if (!activeToken) return;
      setErrorMsg("");
      try {
        const [bk, bl, sv] = await Promise.all([
          api.adminListBookings(activeToken, filterDate),
          api.adminListBlocks(activeToken),
          api.adminListServices(activeToken),
        ]);
        setBookings(bk);
        setBlocks(bl);
        setServices(sv);
      } catch (err) {
        if (err.status === 401) {
          handleLogout();
          setLoginError("Session expired. Please sign in again.");
        } else {
          setErrorMsg(err.message);
        }
      }
    },
    [dateFilter, handleLogout]
  );

  useEffect(() => {
    if (token) {
      loadAll(token, dateFilter);
    }
  }, [token, dateFilter, loadAll]);

  async function handleLogin(e) {
    e.preventDefault();
    setLoggingIn(true);
    setLoginError("");
    try {
      const res = await api.adminLogin(adminEmail.trim(), password);
      sessionStorage.setItem(STORAGE_KEY, res.access_token);
      setToken(res.access_token);
      setPassword("");
    } catch (err) {
      setLoginError(err.message);
    } finally {
      setLoggingIn(false);
    }
  }

  async function handleCancelBooking(id) {
    setErrorMsg("");
    setStatusMsg("");
    try {
      await api.adminCancelBooking(token, id);
      setStatusMsg("Booking cancelled and slot released.");
      await loadAll(token);
      onDataChanged?.();
    } catch (err) {
      setErrorMsg(err.message);
    }
  }

  async function handleAddBlock(e) {
    e.preventDefault();
    setErrorMsg("");
    setStatusMsg("");
    try {
      await api.adminCreateBlock(token, {
        blocked_date: blockDate,
        reason: blockReason.trim() || "Holiday / Closed",
      });
      setBlockDate("");
      setBlockReason("");
      setStatusMsg("Date blocked.");
      await loadAll(token);
      onDataChanged?.();
    } catch (err) {
      setErrorMsg(err.message);
    }
  }

  async function handleDeleteBlock(id) {
    setErrorMsg("");
    setStatusMsg("");
    try {
      await api.adminDeleteBlock(token, id);
      setStatusMsg("Blocked date removed.");
      await loadAll(token);
      onDataChanged?.();
    } catch (err) {
      setErrorMsg(err.message);
    }
  }

  async function handleAddService(e) {
    e.preventDefault();
    setErrorMsg("");
    setStatusMsg("");
    try {
      await api.adminCreateService(token, {
        name: newSvcName.trim(),
        description: newSvcDesc.trim(),
        duration_minutes: Number(newSvcDuration),
        price_npr: Number(newSvcPrice),
        is_active: true,
      });
      setNewSvcName("");
      setNewSvcDesc("");
      setNewSvcDuration("30");
      setNewSvcPrice("300");
      setStatusMsg("Service added.");
      await loadAll(token);
      onDataChanged?.();
    } catch (err) {
      setErrorMsg(err.message);
    }
  }

  async function handleToggleService(svc) {
    setErrorMsg("");
    setStatusMsg("");
    try {
      await api.adminUpdateService(token, svc.id, { is_active: !svc.is_active });
      await loadAll(token);
      onDataChanged?.();
    } catch (err) {
      setErrorMsg(err.message);
    }
  }

  if (!token) {
    return (
      <section className="card">
        <h2>Owner admin sign in</h2>
        {demoMode ? (
          <div className="demo-hint-box">
            <div>
              <strong>Browser Demo Mode:</strong> Sign in with <code>admin@example.com</code> /{" "}
              <code>AdminDemo123!</code>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                setAdminEmail("admin@example.com");
                setPassword("AdminDemo123!");
              }}
            >
              Fill demo credentials
            </button>
          </div>
        ) : (
          <p className="muted small">
            Protected with Argon2id + JWT. Use your configured <code>DEMO_ADMIN_EMAIL</code> and{" "}
            <code>DEMO_ADMIN_PASSWORD</code> from <code>.env</code>.
          </p>
        )}
        {loginError && <div className="alert alert-error">{loginError}</div>}
        <form className="form" onSubmit={handleLogin}>
          <label className="field">
            <span>Email</span>
            <input
              type="email"
              required
              placeholder="owner@example.test"
              value={adminEmail}
              onChange={(e) => setAdminEmail(e.target.value)}
            />
          </label>
          <label className="field">
            <span>Password</span>
            <input
              type="password"
              required
              placeholder="Enter admin password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <button className="btn btn-primary btn-block" type="submit" disabled={loggingIn}>
            {loggingIn ? "Signing in..." : "Sign in"}
          </button>
        </form>
      </section>
    );
  }

  return (
    <div className="admin-wrap">
      <div className="admin-bar">
        <div className="subtabs">
          <button
            type="button"
            className={`subtab ${tab === "bookings" ? "active" : ""}`}
            onClick={() => setTab("bookings")}
          >
            Bookings ({bookings.filter((b) => b.status === "confirmed").length})
          </button>
          <button
            type="button"
            className={`subtab ${tab === "blocks" ? "active" : ""}`}
            onClick={() => setTab("blocks")}
          >
            Blocked ({blocks.length})
          </button>
          <button
            type="button"
            className={`subtab ${tab === "services" ? "active" : ""}`}
            onClick={() => setTab("services")}
          >
            Services ({services.length})
          </button>
        </div>
        <button className="btn btn-secondary btn-sm" type="button" onClick={handleLogout}>
          Sign out
        </button>
      </div>

      {statusMsg && <div className="alert alert-ok">{statusMsg}</div>}
      {errorMsg && <div className="alert alert-error">{errorMsg}</div>}

      {tab === "bookings" && (
        <section className="card">
          <div className="card-head">
            <h2>Bookings</h2>
            <div className="filter-inline">
              <input
                type="date"
                aria-label="Filter by date"
                value={dateFilter}
                onChange={(e) => setDateFilter(e.target.value)}
              />
              {dateFilter && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setDateFilter("")}
                >
                  All
                </button>
              )}
            </div>
          </div>

          {bookings.length === 0 ? (
            <div className="empty-box">No bookings found for this filter.</div>
          ) : (
            <div className="list-stack">
              {bookings.map((bk) => (
                <div key={bk.id} className="admin-item">
                  <div className="admin-item-main">
                    <div className="admin-item-title">
                      <strong>{bk.customer_name}</strong>
                      <span className={`badge badge-${bk.status}`}>{bk.status}</span>
                    </div>
                    <div className="muted small">
                      {bk.service_name} · {bk.date_local} at {bk.time_label} NPT
                    </div>
                    <div className="muted small">
                      {bk.customer_phone} · Ref <code>{bk.reference_code}</code>
                    </div>
                  </div>
                  {bk.status === "confirmed" && (
                    <button
                      type="button"
                      className="btn btn-danger btn-sm"
                      onClick={() => handleCancelBooking(bk.id)}
                    >
                      Cancel
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {tab === "blocks" && (
        <section className="card">
          <h2>Block holiday dates</h2>
          <form className="form form-inline" onSubmit={handleAddBlock}>
            <label className="field">
              <span>Date</span>
              <input
                type="date"
                required
                value={blockDate}
                onChange={(e) => setBlockDate(e.target.value)}
              />
            </label>
            <label className="field">
              <span>Reason</span>
              <input
                type="text"
                placeholder="Festival / Closed"
                value={blockReason}
                onChange={(e) => setBlockReason(e.target.value)}
              />
            </label>
            <button className="btn btn-primary" type="submit">
              Block date
            </button>
          </form>

          <div className="list-stack" style={{ marginTop: "1rem" }}>
            {blocks.length === 0 ? (
              <div className="empty-box">No dates blocked yet.</div>
            ) : (
              blocks.map((bl) => (
                <div key={bl.id} className="admin-item">
                  <div className="admin-item-main">
                    <strong>{bl.blocked_date}</strong>
                    <div className="muted small">{bl.reason}</div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => handleDeleteBlock(bl.id)}
                  >
                    Unblock
                  </button>
                </div>
              ))
            )}
          </div>
        </section>
      )}

      {tab === "services" && (
        <section className="card">
          <h2>Services</h2>
          <div className="list-stack">
            {services.map((svc) => (
              <div key={svc.id} className="admin-item">
                <div className="admin-item-main">
                  <div className="admin-item-title">
                    <strong>{svc.name}</strong>
                    <span className={`badge ${svc.is_active ? "badge-confirmed" : "badge-cancelled"}`}>
                      {svc.is_active ? "active" : "hidden"}
                    </span>
                  </div>
                  <div className="muted small">
                    {svc.duration_minutes} min · NPR {svc.price_npr}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => handleToggleService(svc)}
                >
                  {svc.is_active ? "Hide" : "Show"}
                </button>
              </div>
            ))}
          </div>

          <h3 className="section-sub">Add a service</h3>
          <form className="form" onSubmit={handleAddService}>
            <label className="field">
              <span>Service name</span>
              <input
                type="text"
                required
                placeholder="e.g. Facial Cleanup"
                value={newSvcName}
                onChange={(e) => setNewSvcName(e.target.value)}
              />
            </label>
            <label className="field">
              <span>Short description</span>
              <input
                type="text"
                placeholder="Optional short note"
                value={newSvcDesc}
                onChange={(e) => setNewSvcDesc(e.target.value)}
              />
            </label>
            <div className="grid-2">
              <label className="field">
                <span>Duration (min)</span>
                <input
                  type="number"
                  min={5}
                  max={480}
                  required
                  value={newSvcDuration}
                  onChange={(e) => setNewSvcDuration(e.target.value)}
                />
              </label>
              <label className="field">
                <span>Price (NPR)</span>
                <input
                  type="number"
                  min={0}
                  required
                  value={newSvcPrice}
                  onChange={(e) => setNewSvcPrice(e.target.value)}
                />
              </label>
            </div>
            <button className="btn btn-primary btn-block" type="submit">
              Add service
            </button>
          </form>
        </section>
      )}
    </div>
  );
}
