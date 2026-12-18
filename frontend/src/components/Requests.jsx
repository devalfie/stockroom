/* Requests panel for stock request submission, fulfillment, and status tracking. */

import { useState } from "react";
import { Label } from "./Auth.jsx";

export function Requests({
  snapshot,
  products,
  locations,
  productName,
  locationName,
  runAction,
  isManager,
  canRecordActivity,
  eventOpen,
}) {
  const [suppliers, setSuppliers] = useState({});

  async function raise(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const response = await runAction(
      `/api/events/${snapshot.event.event_id}/requests`,
      {
        method: "POST",
        body: {
          location_id: form.get("location_id"),
          sku: form.get("sku"),
          quantity: Number(form.get("quantity")),
          notes: form.get("notes"),
        },
      },
      "Stock request submitted",
    );
    if (response) formElement.reset();
  }
  return (
    <>
      <section className="panel">
        <header className="panel-heading">
          <div>
            <h2>Raise a stock request</h2>
            <p>Requests do not change stock until fulfilled.</p>
          </div>
        </header>
        {eventOpen && canRecordActivity ? (
          <form className="form-row request-form" onSubmit={raise}>
          <div>
            <Label htmlFor="request-location">Requesting location</Label>
            <select id="request-location" name="location_id" required>
              {locations.map((location) => (
                <option key={location.location_id} value={location.location_id}>
                  {location.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <Label htmlFor="request-product">Product</Label>
            <select id="request-product" name="sku" required>
              {products.map((product) => (
                <option key={product.sku} value={product.sku}>
                  {product.name} · {product.variant}
                </option>
              ))}
            </select>
          </div>
          <div>
            <Label htmlFor="request-quantity">Quantity</Label>
            <input
              id="request-quantity"
              name="quantity"
              type="number"
              min="1"
              step="1"
              required
              defaultValue="1"
            />
          </div>
          <div>
            <Label htmlFor="request-notes">Notes</Label>
            <input
              id="request-notes"
              name="notes"
              placeholder="Reason (optional)"
              maxLength="1000"
            />
          </div>
          <button className="button primary">Submit request</button>
          </form>
        ) : (
          <p className="empty-state">
            {!eventOpen
              ? "This event is closed or archived. New requests are disabled."
              : "Your account cannot raise stock requests."}
          </p>
        )}
      </section>
      <section className="panel">
        <header className="panel-heading">
          <div>
            <h2>Request history</h2>
            <p>Pending, fulfilled and cancelled requests</p>
          </div>
        </header>
        <div className="table-wrap">
          <table className="responsive-table request-table">
            <thead>
              <tr>
                <th>Raised</th>
                <th>Location</th>
                <th>Product</th>
                <th>Qty</th>
                <th>Status</th>
                <th>Supplier</th>
                <th>Notes</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {snapshot.requests.map((item) => (
                <tr key={item.request_id}>
                  <td data-label="Raised">
                    {new Date(item.timestamp).toLocaleString()}
                    <small>{item.request_id}</small>
                  </td>
                  <td data-label="Location">{locationName(item.requesting_location)}</td>
                  <td data-label="Product">{productName(item.sku)}</td>
                  <td data-label="Qty">{item.quantity}</td>
                  <td data-label="Status">
                    <span
                      className={`status-pill ${item.status.toLowerCase()}`}
                    >
                      {item.status}
                    </span>
                  </td>
                  <td data-label="Supplier">
                    {item.fulfilled_from
                      ? locationName(item.fulfilled_from)
                      : "—"}
                  </td>
                  <td data-label="Notes">{item.notes || "—"}</td>
                  <td data-label="Action" className="responsive-action-cell">
                    {item.status === "PENDING" && isManager && eventOpen && (
                      <div className="action-cell">
                        <select
                          aria-label={`Supplier for ${item.request_id}`}
                          value={suppliers[item.request_id] || ""}
                          onChange={(event) =>
                            setSuppliers((current) => ({
                              ...current,
                              [item.request_id]: event.target.value,
                            }))
                          }
                        >
                          <option value="" disabled>
                            Supply from…
                          </option>
                          {locations
                            .filter(
                              (location) =>
                                location.location_id !==
                                item.requesting_location,
                            )
                            .map((location) => (
                              <option
                                key={location.location_id}
                                value={location.location_id}
                              >
                                {location.name} (
                                {snapshot.stock[location.location_id]?.[
                                  item.sku
                                ] ?? 0}
                                )
                              </option>
                            ))}
                        </select>
                        <button
                          className="button primary"
                          disabled={!suppliers[item.request_id]}
                          onClick={() => {
                            const supplying_location =
                              suppliers[item.request_id];
                            runAction(
                              `/api/events/${snapshot.event.event_id}/requests/${item.request_id}/fulfill`,
                              { method: "POST", body: { supplying_location } },
                              "Request fulfilled",
                            );
                          }}
                        >
                          Fulfill
                        </button>
                        <button
                          className="button danger"
                          onClick={() =>
                            runAction(
                              `/api/events/${snapshot.event.event_id}/requests/${item.request_id}/cancel`,
                              { method: "POST" },
                              "Request cancelled",
                            )
                          }
                        >
                          Cancel
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
              {!snapshot.requests.length && (
                <tr className="empty-row">
                  <td className="empty-state" colSpan="8">
                    No requests raised.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
