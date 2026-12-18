import { render } from "@testing-library/react";
import { vi } from "vitest";

import { Inventory } from "../../frontend/src/components/Inventory.jsx";

const snapshot = {
  products: [
    {
      sku: "TSHIRT-BLACK-L",
      name: "Tour T-shirt",
      variant: "Black / Large",
      barcode: "12345",
    },
  ],
  locations: [
    { location_id: "MAIN", name: "Main Stock" },
    { location_id: "STAND1", name: "Stand 1" },
  ],
  stock: {
    MAIN: { "TSHIRT-BLACK-L": 18 },
    STAND1: { "TSHIRT-BLACK-L": 7 },
  },
  sales: [{ sku: "TSHIRT-BLACK-L", quantity: 5 }],
};

export function renderInventory(overrides = {}) {
  return render(
    <Inventory
      snapshot={snapshot}
      stockRows={[]}
      query=""
      setQuery={vi.fn()}
      isManager={false}
      runAction={vi.fn()}
      eventId="event-1"
      openScanner={vi.fn()}
      refresh={vi.fn()}
      {...overrides}
    />,
  );
}
