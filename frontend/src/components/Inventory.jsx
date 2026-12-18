/* Inventory panel for product searches, stock tables, and product catalogue maintenance. */

import { useState } from "react";
import { Label } from "./Auth.jsx";
import { FormDialog } from "./Shared.jsx";

export function Inventory({
  snapshot,
  stockRows,
  query,
  setQuery,
  isManager,
  runAction,
  eventId,
  openScanner,
  refresh,
}) {
  const [dialog, setDialog] = useState(null);
  const [importErrors, setImportErrors] = useState([]);
  const filteredProducts = snapshot.products.filter((product) =>
    `${product.name} ${product.variant} ${product.sku} ${product.barcode || ""}`
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  async function editProduct(product) {
    setDialog({
      title: `Edit ${product.name}`,
      fields: [
        {
          name: "name",
          label: "Product name",
          required: true,
          value: product.name,
        },
        {
          name: "variant",
          label: "Variant / size",
          required: true,
          value: product.variant,
        },
        {
          name: "description",
          label: "Description",
          value: product.description || "",
        },
        { name: "barcode", label: "Barcode", value: product.barcode || "" },
      ],
      onSubmit: async ({ name, variant, description, barcode }) =>
        Boolean(
          await runAction(
            `/api/events/${eventId}/products/${encodeURIComponent(product.sku)}`,
            {
              method: "PATCH",
              body: {
                name,
                variant,
                description,
                barcode: barcode.trim() || null,
              },
            },
            "Product updated",
          ),
        ),
    });
  }
  async function addProduct(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const response = await runAction(
      `/api/events/${eventId}/products`,
      {
        method: "POST",
        body: {
          sku: form.get("sku"),
          name: form.get("name"),
          variant: form.get("variant"),
          description: form.get("description"),
          barcode: form.get("barcode") || null,
        },
      },
      "Product added",
    );
    if (response) formElement.reset();
  }
  async function importCsv(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setImportErrors([]);
    const response = await runAction(
      `/api/events/${eventId}/products/import`,
      {
        method: "POST",
        headers: { "Content-Type": "text/csv" },
        body: await file.text(),
      },
      "CSV import completed",
    );
    if (response) {
      const result = await response.json();
      setImportErrors(result.errors);
    }
    event.target.value = "";
  }
  return (
    <>
      <section className="panel">
        <header className="panel-heading">
          <div>
            <h2>On-hand by SKU</h2>
            <p>Opening stock + received − sent − sold</p>
          </div>
          <input
            className="search-input"
            aria-label="Search products"
            placeholder="Search products"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </header>
        <div className="table-wrap">
          <table className="responsive-table inventory-table">
            <thead>
              <tr>
                <th>Product / SKU</th>
                {snapshot.locations.map((location) => (
                  <th key={location.location_id}>{location.name}</th>
                ))}
                <th>Units sold</th>
              </tr>
            </thead>
            <tbody>
              {filteredProducts.length > 0 ? (
                filteredProducts.map((product) => (
                  <tr key={product.sku}>
                    <td data-label="Product / SKU">
                      <strong>{product.name}</strong>
                      <small>
                        {product.variant} · {product.sku}
                        {product.barcode ? ` · ${product.barcode}` : ""}
                      </small>
                      {isManager && (
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => editProduct(product)}
                        >
                          Edit
                        </button>
                      )}
                    </td>
                    {snapshot.locations.map((location) => (
                      <td key={location.location_id} data-label={location.name}>
                        {snapshot.stock[location.location_id]?.[product.sku] ?? 0}
                      </td>
                    ))}
                    <td data-label="Units sold">
                      {snapshot.sales
                        .filter((sale) => sale.sku === product.sku)
                        .reduce((sum, sale) => sum + sale.quantity, 0)}
                    </td>
                  </tr>
                ))
              ) : (
                <tr className="empty-row">
                  <td className="empty-state" colSpan={snapshot.locations.length + 2}>
                    No products match your search.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
      {isManager && (
        <section className="panel settings-panel">
          <header className="panel-heading">
            <div>
              <h2>Product catalogue</h2>
              <p>
                Add items, register scan codes, or import a CSV with sku, name,
                variant columns.
              </p>
            </div>
            <label className="button file-button">
              Import CSV
              <input type="file" accept=".csv,text/csv" onChange={importCsv} />
            </label>
          </header>
          {importErrors.length > 0 && (
            <div className="import-errors" role="alert">
              <strong>
                {importErrors.length} CSV row
                {importErrors.length === 1 ? "" : "s"} skipped
              </strong>
              <ul>
                {importErrors.map((row) => (
                  <li key={row.row}>
                    Row {row.row}: {row.error}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <form className="inline-form" onSubmit={addProduct}>
            <div>
              <Label htmlFor="catalogue-sku">SKU</Label>
              <input id="catalogue-sku" name="sku" placeholder="e.g. ACME-TEE-BLK-M" required />
            </div>
            <div>
              <Label htmlFor="catalogue-name">Product name</Label>
              <input id="catalogue-name" name="name" placeholder="Product name" required />
            </div>
            <div>
              <Label htmlFor="catalogue-variant">Variant / size</Label>
              <input id="catalogue-variant" name="variant" placeholder="e.g. Black / Medium" required />
            </div>
            <div>
              <Label htmlFor="catalogue-barcode">Barcode (optional)</Label>
              <input id="catalogue-barcode" name="barcode" placeholder="Barcode" />
            </div>
            <div>
              <Label htmlFor="catalogue-description">Description (optional)</Label>
              <input id="catalogue-description" name="description" placeholder="Description" />
            </div>
            <button className="button primary">Add product</button>
          </form>
        </section>
      )}
      {dialog && <FormDialog dialog={dialog} onClose={() => setDialog(null)} />}
    </>
  );
}
