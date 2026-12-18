/* Reconciliation screen for count checks and variance reviews. */

import { Label } from "./Auth.jsx";

export function Reconcile({
  snapshot,
  products,
  locations,
  productName,
  locationName,
  runAction,
  isManager,
}) {
  async function count(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const response = await runAction(
      `/api/events/${snapshot.event.event_id}/closing-counts`,
      {
        method: "POST",
        body: {
          location_id: form.get("location_id"),
          sku: form.get("sku"),
          physical_quantity: Number(form.get("physical_quantity")),
          notes: form.get("notes"),
        },
      },
      "Physical count recorded",
    );
    if (response) formElement.reset();
  }
  return (
    <>
      {isManager && (
        <section className="panel">
          <header className="panel-heading">
            <div>
              <h2>Record a physical count</h2>
              <p>
                Counts are reconciliation records and do not rewrite calculated
                stock.
              </p>
            </div>
          </header>
          <form className="form-row request-form" onSubmit={count}>
            <div>
              <Label htmlFor="count-location">Location</Label>
              <select id="count-location" name="location_id" required>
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
            <div>
              <Label htmlFor="count-product">Product</Label>
              <select id="count-product" name="sku" required>
                {products.map((product) => (
                  <option key={product.sku} value={product.sku}>
                    {product.name} · {product.variant}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="count-quantity">Physical quantity</Label>
              <input
                id="count-quantity"
                name="physical_quantity"
                type="number"
                min="0"
                step="1"
                required
              />
            </div>
            <div>
              <Label htmlFor="count-notes">Notes</Label>
              <input id="count-notes" name="notes" maxLength="1000" />
            </div>
            <button className="button primary">Save count</button>
          </form>
        </section>
      )}
      <section className="panel">
        <header className="panel-heading">
          <div>
            <h2>Stock reconciliation</h2>
            <p>Variance = physical count − expected ledger stock</p>
          </div>
        </header>
        <div className="table-wrap">
          <table className="responsive-table reconciliation-table">
            <thead>
              <tr>
                <th>Counted at</th>
                <th>Location</th>
                <th>Product</th>
                <th>Expected</th>
                <th>Physical</th>
                <th>Variance</th>
                <th>Notes</th>
                <th>Recorded by</th>
              </tr>
            </thead>
            <tbody>
              {snapshot.closing_counts.map((item) => (
                <tr key={item.count_id}>
                  <td data-label="Counted at">{new Date(item.timestamp).toLocaleString()}</td>
                  <td data-label="Location">{locationName(item.location_id)}</td>
                  <td data-label="Product">{productName(item.sku)}</td>
                  <td data-label="Expected">{item.expected_quantity}</td>
                  <td data-label="Physical">{item.physical_quantity}</td>
                  <td
                    data-label="Variance"
                    className={
                      item.variance === 0
                        ? "variance-zero"
                        : item.variance < 0
                          ? "variance-negative"
                          : "variance-positive"
                    }
                  >
                    {item.variance > 0 ? `+${item.variance}` : item.variance}
                  </td>
                  <td data-label="Notes">{item.notes || "—"}</td>
                  <td data-label="Recorded by">{item.created_by}</td>
                </tr>
              ))}
              {!snapshot.closing_counts.length && (
                <tr className="empty-row">
                  <td colSpan="8" className="empty-state">
                    No physical counts recorded.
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
