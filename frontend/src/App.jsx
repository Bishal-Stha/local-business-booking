import React, { useCallback, useEffect, useState } from "react";
import { api, isDemoMode, subscribeDemoMode } from "./api.js";
import AdminPanel from "./components/AdminPanel.jsx";
import CustomerBooking from "./components/CustomerBooking.jsx";

export default function App() {
  const [view, setView] = useState("book");
  const [business, setBusiness] = useState(null);
  const [services, setServices] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [demoMode, setDemoMode] = useState(() => isDemoMode());

  useEffect(() => {
    return subscribeDemoMode((active) => setDemoMode(active));
  }, []);

  const loadPublic = useCallback(async () => {
    setLoading(true);
    try {
      const [biz, svcs] = await Promise.all([api.getBusiness(), api.getServices()]);
      setBusiness(biz);
      setServices(Array.isArray(svcs) ? svcs : []);
      setDemoMode(isDemoMode());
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
            <div className={`sample-tag ${demoMode ? "sample-tag-demo" : ""}`}>
              {demoMode
                ? "Demo Mode (Browser Storage) · Asia/Kathmandu (UTC+5:45)"
                : "Sample Prototype · Asia/Kathmandu (UTC+5:45)"}
            </div>
            <h1 className="brand">{business?.name || "Sample Itahari Salon & Grooming"}</h1>
            <p className="tagline">
              {business?.address || "Itahari-6, Sunsari · Sample Prototype"}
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
          <section className="card loading-card">
            <p className="muted">Loading booking schedule...</p>
          </section>
        ) : loadError ? (
          <section className="card">
            <div className="alert alert-error">{loadError}</div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem", marginTop: "0.75rem" }}>
              <button className="btn btn-primary" type="button" onClick={loadPublic}>
                Retry
              </button>
            </div>
          </section>
        ) : view === "book" ? (
          <CustomerBooking business={business} services={services || []} />
        ) : (
          <AdminPanel onDataChanged={loadPublic} demoMode={demoMode} />
        )}
      </main>

      <footer className="footer">
        Sample local business booking prototype · All times shown in{" "}
        <strong>Asia/Kathmandu (UTC+5:45)</strong> · Stored in{" "}
        {demoMode ? "Browser Local Storage" : "UTC"} · Placeholder WhatsApp{" "}
        <code>{business?.whatsapp_number || "9779800000000"}</code>
      </footer>
    </div>
  );
}
