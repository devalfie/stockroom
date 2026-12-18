import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Overview } from "../../frontend/src/components/Overview.jsx";

vi.mock("recharts", () => {
  const Container = ({ children }) => children;
  const Empty = () => null;
  return {
    Bar: Empty,
    BarChart: Container,
    CartesianGrid: Empty,
    Legend: Empty,
    ResponsiveContainer: Container,
    Tooltip: Empty,
    XAxis: Empty,
    YAxis: Empty,
  };
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Quick stock entry", () => {
  it("shows available stock and blocks an over-quantity entry", () => {
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    );
    const snapshot = {
      event: { event_id: "event-1" },
      stock: { MAIN: { HAT: 3 }, STAND: { HAT: 0 } },
      sales: [],
      movements: [],
      requests: [],
      notifications: [],
      low_stock: [],
    };
    const runAction = vi.fn().mockResolvedValue({});

    render(
      <Overview
        snapshot={snapshot}
        productName={(sku) => sku}
        locationName={(id) => ({ MAIN: "Main stock", STAND: "Stand 1" })[id]}
        runAction={runAction}
        setEntryMode={vi.fn()}
        entryMode="transfer"
        products={[{ sku: "HAT", name: "Team Hat", variant: "Black" }]}
        locations={[
          { location_id: "MAIN", name: "Main stock" },
          { location_id: "STAND", name: "Stand 1" },
        ]}
        available={(locationId, sku) => snapshot.stock[locationId]?.[sku] ?? 0}
        canRecordActivity
        eventOpen
        openScanner={vi.fn()}
      />,
    );

    fireEvent.change(screen.getByLabelText("Product"), {
      target: { value: "HAT" },
    });
    fireEvent.change(screen.getByLabelText("From"), {
      target: { value: "MAIN" },
    });
    fireEvent.change(screen.getByLabelText("Quantity"), {
      target: { value: "4" },
    });

    expect(screen.getByRole("status")).toHaveTextContent(
      "Available at Main stock: 3 units",
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Requested quantity exceeds the 3 units available at Main stock.",
    );
    expect(screen.getByRole("button", { name: "Record transfer" })).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Quantity"), {
      target: { value: "2" },
    });
    fireEvent.change(screen.getByLabelText("To"), {
      target: { value: "STAND" },
    });
    fireEvent.submit(
      screen.getByRole("button", { name: "Record transfer" }).closest("form"),
    );

    expect(runAction).toHaveBeenCalledWith(
      "/api/events/event-1/movements",
      {
        method: "POST",
        body: {
          from_location: "MAIN",
          to_location: "STAND",
          sku: "HAT",
          quantity: 2,
          notes: "",
        },
      },
      "Transfer recorded",
    );
  });
});
