import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import AdminPanel from "./components/AdminPanel.jsx";
import CustomerBooking from "./components/CustomerBooking.jsx";

function kathmanduTodayIso() {
  const nptOffsetMs = (5 * 60 + 45) * 60 * 1000;
  return new Date(Date.now() + nptOffsetMs).toISOString().slice(0, 10);
}

function buildSampleBusiness() {
  return {
    name: "Sample Itahari Salon & Grooming",
    address: "Itahari-6, Sunsari · Offline UI Preview",
    whatsapp_number: "9779800000000",
    today_local: kathmanduTodayIso(),
    working_hours: [
      { weekday: 0, is_closed: false },
      { weekday: 1, is_closed: false },
      { weekday: 2, is_closed: false },
      { weekday: 3, is_closed: false },
      { weekday: 4, is_closed: false },
      { weekday: 5, is_closed: true },
      { weekday: 6, is_closed: false },
    ],
    blocked_dates: [],
  };
}

const SAMPLE_SERVICES = [
  {
    id: 1,
    name: "Haircut & Styling",
    description: "Classic cut, wash, and blow-dry finish.",
    duration_minutes: 30,
    price_npr: 350,
  },
  {
    id: 2,
    name: "Beard Trim & Hot Towel",
    description: "Precision beard shaping with soothing hot towel.",
    duration_minutes: 20,
    price_npr: 200,
  },
  {
    id: 3,
    name: "Haircut + Beard Combo",
    description: "Complete grooming session at a bundled rate.",
    duration_minutes: 45,
    price_npr: 500,
  },
  {
    id: 4,
    name: "Head Massage & Wash",
    description: "Relaxing oil massage followed by shampoo.",
    duration_minutes: 30,
    price_npr: 400,
  },
];

export default function App() {
  const [view, setView] = useState("book");
  const [business, setBusiness] = useState(null);
  const [services, setServices] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [offlineDemo, setOfflineDemo] = useState(false);

  const loadPublic = useCallback(async () => {
    setLoading(true);
    setOfflineDemo(false);
    try {
      const [biz, svcs] = await Promise.all([api.getBusiness(), api.getServices()]);
      setBusiness(biz);
      setServices(Array.isArray(svcs) ? svcs : []);
      setLoadError("");
    } catch (err) {
      setLoadError(
        `Could not reach the booking API (${err.message}). Make sure the FastAPI server is running on port 8000.`
      );
    } finally {
      setLoading(false);
    }
  }, []);

  function startOfflineDemo() {
    setBusiness(buildSampleBusiness());
    setServices(SAMPLE_SERVICES);
    setLoadError("");
    setOfflineDemo(true);
    setView("book");
  }

  useEffect(() => {
    loadPublic();
  }, [loadPublic]);

  return (
    <div className="page">
      <header className="header">
        <div className="header-inner">
          <div>
            <div className="sample-tag">Sample Prototype · Asia/Kathmandu (UTC+5:45)</div>
            <h1 className="brand">{business?.name || "Sample Local Salon Booking"}</h1>
            <p className="tagline">
              {business?.address || "Sample address · placeholder WhatsApp number"}
            </p>
          </div>
          <nav className="mode-toggle" aria-label="View switch">
            <button
              type="button"
              className={`mode-btn ${view === "book" ? "active" : ""}`}
              onClick={() => setView("book")}
            >
              Book
            </button>
            <button
              type="button"
              className={`mode-btn ${view === "admin" ? "active" : ""}`}
              onClick={() => setView("admin")}
            >
              Owner
            </button>
          </nav>
        </div>
      </header>

      <main className="main">
        {loading ? (
          <section className="card">
            <p className="muted">Loading booking schedule...</p>
          </section>
        ) : loadError ? (
          <section className="card">
            <div className="alert alert-error">{loadError}</div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem", marginTop: "0.75rem" }}>
              <button className="btn btn-primary" type="button" onClick={loadPublic}>
                Retry
              </button>
              <button className="btn btn-secondary" type="button" onClick={startOfflineDemo}>
                Preview Sample Schedule (Offline Demo)
              </button>
            </div>
          </section>
        ) : view === "book" ? (
          <>
            {offlineDemo && (
              <div className="alert alert-ok" role="status" style={{ marginBottom: "1rem" }}>
                <strong>Offline UI Preview:</strong> Exploring sample schedule for{" "}
                <strong>Sample Itahari Salon &amp; Grooming</strong> without a live backend.{" "}
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  style={{ marginLeft: "0.5rem" }}
                  onClick={loadPublic}
                >
                  Reconnect to API
                </button>
              </div>
            )}
            <CustomerBooking
              business={business}
              services={services || []}
              offlineDemo={offlineDemo}
            />
          </>
        ) : offlineDemo ? (
          <section className="card">
            <div className="alert alert-error">
              Owner panel requires a live FastAPI backend. Connect <code>VITE_API_URL</code> or
              run the backend locally to manage bookings and services.
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem", marginTop: "0.75rem" }}>
              <button className="btn btn-primary" type="button" onClick={loadPublic}>
                Reconnect to API
              </button>
              <button className="btn btn-secondary" type="button" onClick={() => setView("book")}>
                Back to Offline Booking Preview
              </button>
            </div>
          </section>
        ) : (
          <AdminPanel onDataChanged={loadPublic} />
        )}
      </main>

      <footer className="footer">
        Sample local business booking prototype · All times shown in{" "}
        <strong>Asia/Kathmandu (UTC+5:45)</strong> · Stored in UTC · Placeholder WhatsApp{" "}
        <code>{business?.whatsapp_number || "9779800000000"}</code>
      </footer>
    </div>
  );
}
