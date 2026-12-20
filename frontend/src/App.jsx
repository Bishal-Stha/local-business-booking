import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import AdminPanel from "./components/AdminPanel.jsx";
import CustomerBooking from "./components/CustomerBooking.jsx";

export default function App() {
  const [view, setView] = useState("book");
  const [business, setBusiness] = useState(null);
  const [services, setServices] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  const loadPublic = useCallback(async () => {
    try {
      const [biz, svcs] = await Promise.all([api.getBusiness(), api.getServices()]);
      setBusiness(biz);
      setServices(svcs);
      setLoadError("");
    } catch (err) {
      setLoadError(
        `Could not reach the booking API (${err.message}). Make sure the FastAPI server is running on port 8000.`
      );
    } finally {
      setLoading(false);
    }
  }, []);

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
            <button className="btn btn-primary" type="button" onClick={loadPublic}>
              Retry
            </button>
          </section>
        ) : view === "book" ? (
          <CustomerBooking business={business} services={services} />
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
