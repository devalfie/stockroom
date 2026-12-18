/* Overview dashboard with KPIs, charts, and quick stock-entry controls. */

import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useState } from "react";
import { Label } from "./Auth.jsx";
import { Stat } from "./Shared.jsx";

export function Overview({
  snapshot,
  productName,
  locationName,
  runAction,
  setEntryMode,
  entryMode,
  products,
  locations,
  available,
  canRecordActivity,
  eventOpen,
  openScanner,
}) {
  const [selectedSku, setSelectedSku] = useState("");
  const [sourceLocation, setSourceLocation] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [entryError, setEntryError] = useState("");
  const totalStock = Object.values(snapshot.stock)
    .flatMap(Object.values)
    .reduce((sum, value) => sum + value, 0);
  const sold = snapshot.sales.reduce((sum, sale) => sum + sale.quantity, 0);
  const chart = locations.map((location) => ({
    name: location.name,
    Stock: Object.values(snapshot.stock[location.location_id] || {}).reduce(
      (sum, n) => sum + n,
      0,
    ),
  }));
  const movementChart = locations.map((location) => ({
    name: location.name,
    "Stock in": snapshot.movements
      .filter((movement) => movement.to_location === location.location_id)
      .reduce((sum, movement) => sum + movement.quantity, 0),
    "Stock out": snapshot.movements
      .filter((movement) => movement.from_location === location.location_id)
      .reduce((sum, movement) => sum + movement.quantity, 0),
    Sold: snapshot.sales
      .filter((sale) => sale.location_id === location.location_id)
      .reduce((sum, sale) => sum + sale.quantity, 0),
  }));
  const movementForm = async (event) => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const data = new FormData(formElement);
    const isTransfer = entryMode === "transfer";
    const enteredQuantity = Number(data.get("quantity"));
    const availableQuantity = available(sourceLocation, selectedSku);
    if (enteredQuantity > availableQuantity) {
      setEntryError(
        `Only ${availableQuantity} units are available at ${locationName(sourceLocation)}.`,
      );
      return;
    }
    setEntryError("");
    const path = isTransfer
      ? `/api/events/${snapshot.event.event_id}/movements`
      : `/api/events/${snapshot.event.event_id}/sales`;
    const body = isTransfer
      ? {
          from_location: data.get("from_location"),
          to_location: data.get("to_location"),
          sku: data.get("sku"),
          quantity: Number(data.get("quantity")),
          notes: data.get("notes"),
        }
      : {
          location_id: data.get("from_location"),
          sku: data.get("sku"),
          quantity: Number(data.get("quantity")),
          notes: data.get("notes"),
        };
    const response = await runAction(
      path,
      { method: "POST", body },
      `${isTransfer ? "Transfer" : "Sale"} recorded`,
    );
    if (response) {
      formElement.reset();
      setSelectedSku("");
      setSourceLocation("");
      setQuantity("1");
    }
  };
  const availableQuantity =
    sourceLocation && selectedSku
      ? available(sourceLocation, selectedSku)
      : null;
  const quantityExceedsAvailable =
    availableQuantity !== null && Number(quantity) > availableQuantity;
  return (
    <>
      <section className="stats-grid">
        <Stat
          title="Units on hand"
          value={totalStock}
          caption="Across all event locations"
        />
        <Stat
          title="Units sold"
          value={sold}
          caption={`${snapshot.sales.length} sales recorded`}
        />
        <Stat
          title="Stock movements"
          value={snapshot.movements.length}
          caption="Transfers logged"
        />
        <Stat
          title="Requests pending"
          value={
            snapshot.requests.filter((item) => item.status === "PENDING").length
          }
          caption="Awaiting fulfillment"
        />
      </section>
      {snapshot.low_stock.length > 0 && (
        <section className="warning-banner">
          <strong>Low stock</strong>
          <span>
            {snapshot.low_stock
              .map(
                (row) =>
                  `${locationName(row.location_id)} · ${productName(row.sku)} (${row.quantity})`,
              )
              .join("  /  ")}
          </span>
        </section>
      )}
      <div className="dashboard-grid">
        <section className="panel">
          <header className="panel-heading">
            <div>
              <h2>Stock by location</h2>
              <p>Calculated current stock · all products</p>
            </div>
            <span className="eyebrow">{locations.length} locations</span>
          </header>
          <div className="chart-area">
            <ResponsiveContainer width="100%" height={240}>
              <BarChart
                data={chart}
                margin={{ top: 8, right: 12, left: -18, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="Stock" fill="#111111" radius={[5, 5, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="stock-list">
            {locations.map((location) => {
              const total = Object.values(
                snapshot.stock[location.location_id] || {},
              ).reduce((sum, value) => sum + value, 0);
              return (
                <div className="stock-list-row" key={location.location_id}>
                  <span>{location.name}</span>
                  <strong>{total} units</strong>
                </div>
              );
            })}
          </div>
        </section>
        <section className="panel quick-panel">
          <header className="panel-heading">
            <div>
              <h2>Quick entry</h2>
              <p>Record event stock activity</p>
            </div>
          </header>
          {!eventOpen || !canRecordActivity ? (
            <p className="empty-state">
              {!eventOpen
                ? "This event is closed or archived. Stock activity is disabled."
                : "Your account can view this event but cannot record stock activity."}
            </p>
          ) : (
            <>
              <div className="mode-tabs">
                <button
                  type="button"
                  aria-pressed={entryMode === "transfer"}
                  className={entryMode === "transfer" ? "selected" : ""}
                  onClick={() => setEntryMode("transfer")}
                >
                  Transfer
                </button>
                <button
                  type="button"
                  aria-pressed={entryMode === "sale"}
                  className={entryMode === "sale" ? "selected" : ""}
                  onClick={() => setEntryMode("sale")}
                >
                  Sale
                </button>
              </div>
              <form className="form-stack quick-entry-form" onSubmit={movementForm}>
            <Label htmlFor="quick-entry-sku">Product</Label>
            <div className="scan-row">
              <select
                id="quick-entry-sku"
                name="sku"
                required
                value={selectedSku}
                onChange={(event) => {
                  setSelectedSku(event.target.value);
                  setEntryError("");
                }}
              >
                <option value="" disabled>
                  Choose product
                </option>
                {products.map((product) => (
                  <option key={product.sku} value={product.sku}>
                    {product.name} · {product.variant}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="button"
                onClick={() =>
                  openScanner((sku) => {
                    setSelectedSku(sku);
                    setEntryError("");
                  })
                }
              >
                Scan
              </button>
            </div>
            <div className="form-row">
              <div>
                <Label htmlFor="quick-entry-source">
                  {entryMode === "transfer" ? "From" : "Stand/location"}
                </Label>
                <select
                  id="quick-entry-source"
                  name="from_location"
                  required
                  value={sourceLocation}
                  onChange={(event) => {
                    setSourceLocation(event.target.value);
                    setEntryError("");
                  }}
                >
                  <option value="" disabled>
                    Choose location
                  </option>
                  {locations.map((location) => (
                    <option
                      key={location.location_id}
                      value={location.location_id}
                    >
                      {location.name}
                    </option>
                  ))}
                </select>
              </div>
              {entryMode === "transfer" && (
                <div>
                  <Label htmlFor="quick-entry-destination">To</Label>
                  <select
                    id="quick-entry-destination"
                    name="to_location"
                    required
                    defaultValue=""
                  >
                    <option value="" disabled>
                      Choose location
                    </option>
                    {locations.map((location) => (
                      <option
                        key={location.location_id}
                        value={location.location_id}
                      >
                        {location.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>
            <Label htmlFor="quick-entry-quantity">Quantity</Label>
            <input
              id="quick-entry-quantity"
              name="quantity"
              type="number"
              min="1"
              step="1"
              required
              value={quantity}
              onChange={(event) => {
                setQuantity(event.target.value);
                setEntryError("");
              }}
            />
            {availableQuantity !== null && (
              <p className="stock-availability" role="status" aria-live="polite">
                Available at {locationName(sourceLocation)}: {availableQuantity}{" "}
                {availableQuantity === 1 ? "unit" : "units"}
              </p>
            )}
            {(entryError || quantityExceedsAvailable) && (
              <p className="error-message" role="alert">
                {entryError ||
                  `Requested quantity exceeds the ${availableQuantity} units available at ${locationName(sourceLocation)}.`}
              </p>
            )}
            <Label htmlFor="quick-entry-notes">Notes (optional)</Label>
            <input
              id="quick-entry-notes"
              name="notes"
              maxLength="1000"
              placeholder="Reason for activity"
            />
            <button
              className="button primary full-button"
              disabled={quantityExceedsAvailable}
            >
              {entryMode === "transfer" ? "Record transfer" : "Record sale"}
            </button>
              </form>
            </>
          )}
        </section>
      </div>
      <section className="panel">
        <header className="panel-heading">
          <div>
            <h2>Stock movement by location</h2>
            <p>
              Transfers received, transfers sent, and units sold during this
              event.
            </p>
          </div>
        </header>
        <div className="chart-area">
          <ResponsiveContainer width="100%" height={250}>
            <BarChart
              data={movementChart}
              margin={{ top: 8, right: 12, left: -18, bottom: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="name" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
              <Tooltip />
              <Legend />
              <Bar dataKey="Stock in" fill="#111111" />
              <Bar dataKey="Stock out" fill="#595959" />
              <Bar dataKey="Sold" fill="#747474" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
      <div className="two-columns">
        <section className="panel">
          <header className="panel-heading">
            <div>
              <h2>Product position</h2>
              <p>Available stock at each location</p>
            </div>
          </header>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Product / SKU</th>
                  {locations.map((location) => (
                    <th key={location.location_id}>{location.name}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {products.map((product) => (
                  <tr key={product.sku}>
                    <td>
                      <strong>{product.name}</strong>
                      <small>
                        {product.variant} · {product.sku}
                      </small>
                    </td>
                    {locations.map((location) => (
                      <td key={location.location_id}>
                        {available(location.location_id, product.sku)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section className="panel">
          <header className="panel-heading">
            <div>
              <h2>Notifications</h2>
              <p>
                {snapshot.notifications.filter((notification) => !notification.read_at).length} unread
              </p>
            </div>
          </header>
          <div className="notification-list">
            {snapshot.notifications.map((notification) => (
              <div
                className="notification-row"
                key={notification.notification_id}
              >
                <span
                  className={notification.read_at ? "read-dot" : "unread-dot"}
                />
                <div>
                  <strong>{notification.message}</strong>
                  <small>
                    {new Date(notification.created_at).toLocaleString()}
                  </small>
                </div>
                {!notification.read_at && (
                  <button
                    className="text-button"
                    onClick={() =>
                      runAction(
                        `/api/events/${snapshot.event.event_id}/notifications/${notification.notification_id}/read`,
                        { method: "POST" },
                        "Notification marked read",
                      )
                    }
                  >
                    Mark read
                  </button>
                )}
              </div>
            ))}
            {!snapshot.notifications.length && (
              <p className="empty-state">No notifications yet.</p>
            )}
          </div>
        </section>
      </div>
    </>
  );
}
