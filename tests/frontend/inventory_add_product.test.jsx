import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderInventory } from "./InventoryTestSupport.jsx";

describe("Inventory product form", () => {
  it("lets a manager add a product through the catalogue form", async () => {
    const runAction = vi.fn().mockResolvedValue({});
    renderInventory({ isManager: true, runAction });

    fireEvent.change(screen.getByLabelText("SKU"), {
      target: { value: "HOODIE-WHITE-M" },
    });
    fireEvent.change(screen.getByPlaceholderText("Product name"), {
      target: { value: "Tour Hoodie" },
    });
    fireEvent.change(screen.getByLabelText("Variant / size"), {
      target: { value: "White / Medium" },
    });
    fireEvent.submit(screen.getByRole("button", { name: "Add product" }).closest("form"));

    await waitFor(() => {
      expect(runAction).toHaveBeenCalledWith(
        "/api/events/event-1/products",
        {
          method: "POST",
          body: {
            sku: "HOODIE-WHITE-M",
            name: "Tour Hoodie",
            variant: "White / Medium",
            description: "",
            barcode: null,
          },
        },
        "Product added",
      );
    });
  });
});
