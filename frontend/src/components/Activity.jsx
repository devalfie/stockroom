/* Activity stream panel for recent event actions and operational history. */



export function Activity({ items, productName, locationName, query, setQuery }) {
  return (
    <section className="panel">
      <header className="panel-heading">
        <div>
          <h2>Transfers & sales</h2>
          <p>{items.length} recorded events · newest first</p>
        </div>
        <input
          className="search-input"
          aria-label="Search activity"
          placeholder="Search activity"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </header>
      <div className="table-wrap">
        <table className="responsive-table activity-table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Type</th>
              <th>Product</th>
              <th>From / location</th>
              <th>Destination</th>
              <th>Qty</th>
              <th>Notes</th>
              <th>Created by</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id}>
                <td data-label="Time">{new Date(item.timestamp).toLocaleString()}</td>
                <td data-label="Type">
                  <span className={`status-pill ${item.type.toLowerCase()}`}>
                    {item.type}
                  </span>
                </td>
                <td data-label="Product">
                  <strong>{productName(item.sku)}</strong>
                  <small>{item.sku}</small>
                </td>
                <td data-label="From / location">{locationName(item.from_location || item.location_id)}</td>
                <td data-label="Destination">
                  {item.to_location ? locationName(item.to_location) : "—"}
                </td>
                <td data-label="Qty">{item.quantity}</td>
                <td data-label="Notes">{item.notes || "—"}</td>
                <td data-label="Created by">{item.created_by || "Legacy import"}</td>
              </tr>
            ))}
            {!items.length && (
              <tr className="empty-row">
                <td colSpan="8" className="empty-state">
                  No activity found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
