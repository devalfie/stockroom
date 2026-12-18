/* Top-level application shell that manages authentication, event selection, snapshot loading, and dashboard navigation. */

import { useCallback, useEffect, useMemo, useState } from "react";
import { AuthScreen, Scanner } from "./components/Auth.jsx";
import { Activity } from "./components/Activity.jsx";
import { Inventory } from "./components/Inventory.jsx";
import { Overview } from "./components/Overview.jsx";
import { Reconcile } from "./components/Reconcile.jsx";
import { Requests } from "./components/Requests.jsx";
import { Setup } from "./components/Setup.jsx";
import { FormDialog, Label, Modal } from "./components/Shared.jsx";
import { NAVIGATION_TABS } from "./constants.js";
import { EVENT_STORAGE_KEY, request } from "./lib/api.js";
import {
  isPreviewMode,
  previewEvents,
  previewSnapshot,
  previewUser,
} from "./lib/preview.js";

function App() {
  const [authStatus, setAuthStatus] = useState(
    isPreviewMode ? { needs_admin: false, needs_event: false } : null,
  );
  const [user, setUser] = useState(isPreviewMode ? previewUser : null);
  const [events, setEvents] = useState(isPreviewMode ? previewEvents : []);
  const [eventId, setEventId] = useState(
    isPreviewMode
      ? previewSnapshot.event.event_id
      : localStorage.getItem(EVENT_STORAGE_KEY) || "",
  );
  const [snapshot, setSnapshot] = useState(
    isPreviewMode ? previewSnapshot : null,
  );
  const [route, setRoute] = useState("overview");
  const [entryMode, setEntryMode] = useState("transfer");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [scanner, setScanner] = useState(false);
  const [scanProduct, setScanProduct] = useState(null);
  const [dialog, setDialog] = useState(null);
  const [query, setQuery] = useState("");
  const [refreshCount, setRefreshCount] = useState(0);

  // The app keeps a lightweight refresh counter so child panels can re-fetch data after mutations.
  const refresh = useCallback(() => setRefreshCount((value) => value + 1), []);
  const permissions = new Set(user?.permissions || []);
  const canManageEvents = permissions.has("MANAGE_EVENTS");
  const canManageStock = permissions.has("MANAGE_STOCK");
  const canManageTeams = permissions.has("MANAGE_TEAMS");
  const canViewReports = permissions.has("VIEW_REPORTS");
  const canRecordActivity = permissions.has("RECORD_ACTIVITY");
  const isAdmin = user?.role === "ADMIN";
  const eventOpen =
    snapshot?.event.status === "OPEN" && !snapshot?.event.archived_at;
  const products = snapshot?.products || [];
  const locations = snapshot?.locations || [];
  const selectedEvent = events.find((event) => event.event_id === eventId);
  const productName = useCallback(
    (sku) => products.find((product) => product.sku === sku)?.name || sku,
    [products],
  );
  const locationName = useCallback(
    (id) =>
      locations.find((location) => location.location_id === id)?.name || id,
    [locations],
  );

  // Bootstrap the initial app state and determine whether the environment still needs setup.
  useEffect(() => {
    if (isPreviewMode) return;
    request("/api/setup/status")
      .then((response) => response.json())
      .then(setAuthStatus)
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    if (isPreviewMode) return;
    request("/api/auth/me")
      .then((response) => response.json())
      .then(setUser)
      .catch(() => setUser(null));
  }, []);

  useEffect(() => {
    if (isPreviewMode || !user) return;
    let live = true;
    request("/api/events")
      .then((response) => response.json())
      .then((items) => {
        if (!live) return;
        setEvents(items);
        const chosen = items.some((event) => event.event_id === eventId)
          ? eventId
          : items[0]?.event_id || "";
        setEventId(chosen);
        if (chosen) localStorage.setItem(EVENT_STORAGE_KEY, chosen);
      })
      .catch((err) => setError(err.message));
    return () => {
      live = false;
    };
  }, [user, refreshCount]);

  useEffect(() => {
    if (isPreviewMode) return;
    if (!user || !eventId) {
      setSnapshot(null);
      return;
    }
    let live = true;
    setLoading(true);
    request(`/api/events/${encodeURIComponent(eventId)}/snapshot`)
      .then((response) => response.json())
      .then((data) => {
        if (live) {
          setSnapshot(data);
          setError("");
        }
      })
      .catch((err) => live && setError(err.message))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [eventId, refreshCount, user]);

  const stockRows = useMemo(() => {
    if (!snapshot) return [];
    return locations.flatMap((location) =>
      products.map((product) => ({
        location_id: location.location_id,
        sku: product.sku,
        name: product.name,
        variant: product.variant,
        barcode: product.barcode,
        quantity: snapshot.stock[location.location_id]?.[product.sku] ?? 0,
      })),
    );
  }, [locations, products, snapshot]);

  async function runAction(path, options, success) {
    if (isPreviewMode) {
      setMessage("Preview mode is read-only. No changes were saved.");
      return null;
    }
    setError("");
    setMessage("");
    try {
      const response = await request(path, options);
      if (success) setMessage(success);
      refresh();
      return response;
    } catch (err) {
      setError(err.message);
      return null;
    }
  }

  async function signOut() {
    if (isPreviewMode) {
      setMessage("Sign out is unavailable in preview mode.");
      return;
    }
    try {
      await request("/api/auth/logout", { method: "POST" });
    } catch (err) {
      setError(err.message);
    } finally {
      setUser(null);
      setSnapshot(null);
      setEvents([]);
    }
  }

  async function downloadReport(format) {
    if (isPreviewMode) {
      setMessage("Report downloads are unavailable in preview mode.");
      return;
    }
    try {
      const response = await request(`/api/events/${eventId}/report.${format}`);
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `event-report-${eventId}.${format}`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  }

  function changeEvent(id) {
    setEventId(id);
    localStorage.setItem(EVENT_STORAGE_KEY, id);
  }

  function scannedProduct(code) {
    const match = products.find(
      (product) =>
        product.sku.toLowerCase() === code.toLowerCase() ||
        product.barcode === code,
    );
    setScanner(false);
    if (!match) {
      setError(
        `No product matches scanned code "${code}". Enter or import its SKU/barcode first.`,
      );
      return;
    }
    scanProduct?.(match.sku);
    setMessage(`Scanned ${match.name} (${match.sku})`);
  }

  if (authStatus === null) {
    return (
      <main className="auth-screen">
        <div className="auth-card">Connecting to Stockroom…</div>
      </main>
    );
  }
  if (!user) {
    return (
      <AuthScreen
        needsAdmin={authStatus.needs_admin}
        needsEvent={authStatus.needs_event}
        onAuth={(nextUser) => {
          setUser(nextUser);
          setAuthStatus({ ...authStatus, needs_admin: false });
        }}
      />
    );
  }
  if (!events.length && !loading) {
    return (
      <main className="auth-screen">
        <section className="auth-card">
          <h1>No event available</h1>
          {canManageEvents ? (
            <>
              <p className="muted">Create an event to begin recording stock.</p>
              <form
                onSubmit={async (event) => {
                  event.preventDefault();
                  const name = new FormData(event.currentTarget).get("name");
                  const response = await runAction(
                    "/api/events",
                    { method: "POST", body: { name } },
                    "Event created",
                  );
                  if (response) refresh();
                }}
              >
                <Label htmlFor="create-first-event-name">Event name</Label>
                <input id="create-first-event-name" name="name" required />
                <button className="button primary full-button">Create event</button>
              </form>
            </>
          ) : (
            <p className="muted">
              Ask a manager to create an event and assign your account the
              required Team access.
            </p>
          )}
          <button className="button" onClick={signOut}>
            Sign out
          </button>
        </section>
      </main>
    );
  }

  const activity = [
    ...(snapshot?.movements || []).map((item) => ({
      ...item,
      type: "TRANSFER",
      id: item.movement_id,
    })),
    ...(snapshot?.sales || []).map((item) => ({
      ...item,
      type: "SALE",
      id: item.sale_id,
    })),
  ].sort((a, b) => b.timestamp.localeCompare(a.timestamp));
  const visibleActivity = activity.filter((item) =>
    `${item.type} ${item.sku} ${productName(item.sku)} ${item.from_location || item.location_id || ""} ${item.to_location || ""}`
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  const available = (locationId, sku) =>
    snapshot?.stock?.[locationId]?.[sku] ?? 0;
  const lowStock = snapshot?.low_stock || [];

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <aside className="sidebar">
        <div className="brand-lockup">
          <div className="brand-mark" aria-hidden="true">
            S<span>.</span>
          </div>
          <div className="brand-name">
            Stockroom<small>EVENT INVENTORY</small>
          </div>
        </div>
        <nav aria-label="Main navigation">
          {NAVIGATION_TABS.map(([id, title]) => (
            <button
              key={id}
              className={`nav-button ${route === id ? "active" : ""}`}
              aria-current={route === id ? "page" : undefined}
              onClick={() => setRoute(id)}
            >
              {title}
            </button>
          ))}
        </nav>
        <div className="sidebar-user">
          <strong>{user.username}</strong>
          <small>{user.role}</small>
          <button className="text-button" onClick={signOut}>
            Sign out
          </button>
        </div>
      </aside>
      <main className="main-area" id="main-content" tabIndex={-1}>
        <header className="topbar">
          <div className="crumb">
            <span className="live-dot" /> EVENT CONTROL <span>/</span>{" "}
            {selectedEvent?.name || "LIVE INVENTORY"}
          </div>
          <div className="top-actions">
            <select
              aria-label="Select event"
              value={eventId}
              onChange={(event) => changeEvent(event.target.value)}
            >
              {events.map((item) => (
                <option key={item.event_id} value={item.event_id}>
                  {item.name}{item.archived_at ? " (Archived)" : ""}
                </option>
              ))}
            </select>
            {canManageEvents && (
              <button
                className="button"
                onClick={() =>
                  setDialog({
                    title: "Create event",
                    fields: [
                      {
                        name: "name",
                        label: "Event name",
                        required: true,
                        maxLength: 120,
                      },
                    ],
                    onSubmit: async ({ name }) => {
                      const response = await runAction(
                        "/api/events",
                        { method: "POST", body: { name: name.trim() } },
                        "Event created",
                      );
                      if (!response) return false;
                      const createdEvent = await response.json();
                      changeEvent(createdEvent.event_id);
                      refresh();
                      return true;
                    },
                  })
                }
              >
                New event
              </button>
            )}
            {canViewReports && (
              <>
                <button
                  className="button"
                  onClick={() => downloadReport("csv")}
                >
                  CSV report
                </button>
                <button
                  className="button"
                  onClick={() => downloadReport("pdf")}
                >
                  PDF report
                </button>
              </>
            )}
          </div>
        </header>
        <section className="content">
          <div className="page-heading">
            <div>
              <p className="eyebrow">Merchandise operations</p>
              <h1>{NAVIGATION_TABS.find(([id]) => id === route)?.[1]}</h1>
              <p className="muted">
                Calculated stock is derived from opening stock, transfers, and
                recorded sales.
              </p>
            </div>
            <div className="heading-user">
              {user.username} <span className="role-chip">{user.role}</span>
            </div>
          </div>
          {isPreviewMode && (
            <div className="preview-banner" role="status">
              <strong>UI preview</strong>
              <span>
                Sample event data only. This preview is read-only; nothing is
                saved or sent to the stock system.
              </span>
            </div>
          )}
          {(error || message) && (
            <div
              className={
                error ? "flash error-message" : "flash success-message"
              }
              role={error ? "alert" : "status"}
            >
              {error || message}
              <button
                className="close-flash"
                onClick={() => {
                  setError("");
                  setMessage("");
                }}
                aria-label="Dismiss"
              >
                <span aria-hidden="true">×</span>
              </button>
            </div>
          )}
          {loading && <p className="muted">Loading event data…</p>}
          {snapshot && !eventOpen && (
            <div className="warning-banner" role="status">
              <strong>
                {snapshot.event.archived_at ? "Event archived" : "Event closed"}
              </strong>
              <span>
                {snapshot.event.archived_at
                  ? "This event is read-only. Reports and history remain available."
                  : "Stock activity and setup changes are disabled. You can still view reports and record closing counts."}
              </span>
            </div>
          )}
          {snapshot && route === "overview" && (
            <Overview
              snapshot={snapshot}
              productName={productName}
              locationName={locationName}
              runAction={runAction}
              setEntryMode={setEntryMode}
              entryMode={entryMode}
              products={products}
              locations={locations}
              available={available}
              canRecordActivity={canRecordActivity}
              eventOpen={eventOpen}
              openScanner={(setter) => {
                setScanProduct(() => setter);
                setScanner(true);
              }}
            />
          )}
          {snapshot && route === "inventory" && (
            <Inventory
              snapshot={snapshot}
              stockRows={stockRows}
              query={query}
              setQuery={setQuery}
              isManager={canManageStock && eventOpen}
              runAction={runAction}
              eventId={eventId}
              openScanner={(setter) => {
                setScanProduct(() => setter);
                setScanner(true);
              }}
              refresh={refresh}
            />
          )}
          {snapshot && route === "activity" && (
            <Activity
              items={visibleActivity}
              productName={productName}
              locationName={locationName}
              query={query}
              setQuery={setQuery}
            />
          )}
          {snapshot && route === "requests" && (
            <Requests
              snapshot={snapshot}
              products={products}
              locations={locations}
              productName={productName}
              locationName={locationName}
              runAction={runAction}
              isManager={canManageStock}
              canRecordActivity={canRecordActivity}
              eventOpen={eventOpen}
            />
          )}
          {snapshot && route === "setup" && (
            <Setup
              snapshot={snapshot}
              eventId={eventId}
              canManageEvents={canManageEvents}
              canManageStock={canManageStock}
              canManageTeams={canManageTeams}
              isAdmin={isAdmin}
              runAction={runAction}
              refresh={refresh}
            />
          )}
          {snapshot && route === "reconcile" && (
            <Reconcile
              snapshot={snapshot}
              products={products}
              locations={locations}
              productName={productName}
              locationName={locationName}
              runAction={runAction}
              isManager={canManageStock && !snapshot.event.archived_at}
            />
          )}
        </section>
      </main>
      <nav className="mobile-nav" aria-label="Mobile navigation">
        {NAVIGATION_TABS.map(([id, title]) => (
          <button
            key={id}
            className={route === id ? "active" : ""}
            aria-current={route === id ? "page" : undefined}
            onClick={() => setRoute(id)}
          >
            {title}
          </button>
        ))}
      </nav>
      {scanner && (
        <Modal
          title="Scan product barcode or QR code"
          onClose={() => setScanner(false)}
        >
          <h2>Scan product barcode or QR code</h2>
          <p className="muted">
            Point the device camera at a code. Camera access requires HTTPS on
            mobile devices.
          </p>
          <Scanner onScan={scannedProduct} onClose={() => setScanner(false)} />
        </Modal>
      )}
      {dialog && <FormDialog dialog={dialog} onClose={() => setDialog(null)} />}
    </div>
  );
}

export default App;
