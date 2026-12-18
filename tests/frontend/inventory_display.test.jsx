import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { FormDialog } from "../../frontend/src/components/Shared.jsx";
import { renderInventory } from "./InventoryTestSupport.jsx";

describe("Inventory display", () => {
  it("shows calculated stock by location and recorded sales", () => {
    renderInventory();

    const row = screen.getByRole("row", { name: /Tour T-shirt/ });
    expect(within(row).getAllByRole("cell").map((cell) => cell.textContent)).toEqual([
      "Tour T-shirtBlack / Large · TSHIRT-BLACK-L · 12345",
      "18",
      "7",
      "5",
    ]);
  });

  it("preserves zero values in shared edit dialogs", () => {
    render(
      <FormDialog
        dialog={{
          title: "Edit opening stock",
          fields: [{
            name: "quantity",
            label: "Quantity",
            type: "number",
            value: 0,
          }],
          onSubmit: vi.fn().mockResolvedValue(true),
        }}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("Quantity")).toHaveValue(0);
  });
});
