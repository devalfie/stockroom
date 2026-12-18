import { useState } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import axe from "axe-core";

import { Activity } from "../../frontend/src/components/Activity.jsx";
import { AuthScreen } from "../../frontend/src/components/Auth.jsx";
import { Inventory } from "../../frontend/src/components/Inventory.jsx";
import { Overview } from "../../frontend/src/components/Overview.jsx";
import { Reconcile } from "../../frontend/src/components/Reconcile.jsx";
import { Requests } from "../../frontend/src/components/Requests.jsx";
import { Setup } from "../../frontend/src/components/Setup.jsx";
import { FormDialog } from "../../frontend/src/components/Shared.jsx";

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
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const snapshot = {
  event: {
    event_id: "event-1",
    name: "Test event",
    status: "OPEN",
    low_stock_threshold: 5,
    notification_team_id: null,
    archived_at: null,
  },
  products: [
    {
      sku: "HAT",
      name: "Team Hat",
      variant: "Black",
      description: "",
      barcode: "12345",
    },
  ],
  locations: [
    { location_id: "MAIN", name: "Main stock" },
    { location_id: "STAND", name: "Stand 1" },
  ],
  stock: { MAIN: { HAT: 8 }, STAND: { HAT: 2 } },
  sales: [
    {
      sale_id: "sale-1",
      timestamp: "2026-11-11T12:00:00Z",
      sku: "HAT",
      location_id: "STAND",
      quantity: 1,
      notes: "",
      created_by: "Alex",
    },
  ],
  movements: [
    {
      movement_id: "movement-1",
      timestamp: "2026-11-11T11:00:00Z",
      sku: "HAT",
      from_location: "MAIN",
      to_location: "STAND",
      quantity: 2,
      notes: "",
      created_by: "Alex",
    },
  ],
  requests: [
    {
      request_id: "REQ-1",
      timestamp: "2026-11-11T10:00:00Z",
      requesting_location: "STAND",
      sku: "HAT",
      quantity: 2,
      status: "PENDING",
      notes: "Low stock",
      fulfilled_from: null,
    },
  ],
  notifications: [],
  event_history: [],
  closing_counts: [
    {
      count_id: "count-1",
      timestamp: "2026-11-11T09:00:00Z",
      location_id: "STAND",
      sku: "HAT",
      expected_quantity: 3,
      physical_quantity: 2,
      variance: -1,
      notes: "One missing",
      created_by: "Alex",
    },
  ],
  low_stock: [],
  current_user: { user_id: "manager-1" },
};

async function expectNoAxeViolations(container) {
  const results = await axe.run(container, {
    rules: {
      "color-contrast": { enabled: false },
      "label-content-name-mismatch": { enabled: false },
    },
  });
  expect(
    results.violations.map(({ id, impact, nodes }) => ({
      id,
      impact,
      elements: nodes.map(({ target, failureSummary }) => ({
        target,
        failureSummary,
      })),
    })),
  ).toEqual([]);
}

describe("WCAG automated accessibility audit", () => {
  it("passes the sign-in form", async () => {
    const { container } = render(<AuthScreen needsAdmin={false} onAuth={vi.fn()} />);
    await expectNoAxeViolations(container);
  });

  it("passes the overview and quick-entry controls", async () => {
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    );
    const { container } = render(
      <main>
        <Overview
          snapshot={snapshot}
          productName={(sku) => sku}
          locationName={(id) => snapshot.locations.find((item) => item.location_id === id)?.name || id}
          runAction={vi.fn()}
          setEntryMode={vi.fn()}
          entryMode="transfer"
          products={snapshot.products}
          locations={snapshot.locations}
          available={(locationId, sku) => snapshot.stock[locationId]?.[sku] ?? 0}
          canRecordActivity
          eventOpen
          openScanner={vi.fn()}
        />
      </main>,
    );
    await expectNoAxeViolations(container);
  });

  it("passes inventory and product-catalogue forms", async () => {
    const { container } = render(
      <main>
        <Inventory
          snapshot={snapshot}
          stockRows={[]}
          query=""
          setQuery={vi.fn()}
          isManager
          runAction={vi.fn()}
          eventId="event-1"
          openScanner={vi.fn()}
          refresh={vi.fn()}
        />
      </main>,
    );
    await expectNoAxeViolations(container);
  });

  it("passes activity history", async () => {
    const { container } = render(
      <main>
        <Activity
          items={[]}
          productName={(sku) => sku}
          locationName={(id) => id}
          query=""
          setQuery={vi.fn()}
        />
      </main>,
    );
    await expectNoAxeViolations(container);
  });

  it("passes stock requests and request actions", async () => {
    const { container } = render(
      <main>
        <Requests
          snapshot={snapshot}
          products={snapshot.products}
          locations={snapshot.locations}
          productName={(sku) => sku}
          locationName={(id) => id}
          runAction={vi.fn()}
          isManager
          canRecordActivity
          eventOpen
        />
      </main>,
    );
    await expectNoAxeViolations(container);
  });

  it("passes event and opening-stock setup forms", async () => {
    const { container } = render(
      <main>
        <Setup
          snapshot={snapshot}
          eventId="event-1"
          canManageEvents
          canManageStock
          canManageTeams={false}
          isAdmin={false}
          runAction={vi.fn()}
          refresh={vi.fn()}
        />
      </main>,
    );
    await expectNoAxeViolations(container);
  });

  it("passes closing-count forms and history", async () => {
    const { container } = render(
      <main>
        <Reconcile
          snapshot={snapshot}
          products={snapshot.products}
          locations={snapshot.locations}
          productName={(sku) => sku}
          locationName={(id) => id}
          runAction={vi.fn()}
          isManager
        />
      </main>,
    );
    await expectNoAxeViolations(container);
  });

  it("passes the shared edit dialog", async () => {
    const { container } = render(
      <main>
        <FormDialog
          dialog={{
            title: "Edit location",
            fields: [{ name: "name", label: "Location name", value: "Stand 1" }],
            onSubmit: vi.fn(),
          }}
          onClose={vi.fn()}
        />
      </main>,
    );
    await expectNoAxeViolations(container);
  });

  it("traps dialog focus, closes with Escape, and restores focus", () => {
    function DialogHarness() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <button type="button" onClick={() => setOpen(true)}>
            Open dialog
          </button>
          {open && (
            <FormDialog
              dialog={{
                title: "Edit location",
                fields: [{ name: "name", label: "Location name", value: "Stand 1" }],
                onSubmit: vi.fn(),
              }}
              onClose={() => setOpen(false)}
            />
          )}
        </>
      );
    }

    render(<DialogHarness />);
    const trigger = screen.getByRole("button", { name: "Open dialog" });
    trigger.focus();
    fireEvent.click(trigger);

    const dialog = screen.getByRole("dialog", { name: "Edit location" });
    const close = screen.getByRole("button", { name: "Close dialog" });
    const save = screen.getByRole("button", { name: "Save" });
    expect(screen.getByRole("textbox", { name: "Location name" })).toHaveFocus();

    close.focus();
    fireEvent.keyDown(close, { key: "Tab", shiftKey: true });
    expect(save).toHaveFocus();
    save.focus();
    fireEvent.keyDown(save, { key: "Tab" });
    expect(close).toHaveFocus();
    fireEvent.keyDown(close, { key: "Escape" });

    expect(dialog).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it("gives inventory controls accessible names", () => {
    render(
      <main>
        <Inventory
          snapshot={snapshot}
          stockRows={[]}
          query=""
          setQuery={vi.fn()}
          isManager
          runAction={vi.fn()}
          eventId="event-1"
          openScanner={vi.fn()}
          refresh={vi.fn()}
        />
      </main>,
    );

    expect(screen.getByRole("textbox", { name: "Search products" })).toBeVisible();
    expect(screen.getByRole("textbox", { name: "SKU" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Add product" })).toBeVisible();
  });
});
