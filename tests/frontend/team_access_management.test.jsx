import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Setup } from "../../frontend/src/components/Setup.jsx";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Team access management", () => {
  it("submits selected Team permissions with the Team form", async () => {
    const fetch = vi.fn().mockImplementation((url) => {
      const body = url.endsWith("/api/users") ? [] : [];
      return Promise.resolve({
        ok: true,
        json: async () => body,
      });
    });
    vi.stubGlobal("fetch", fetch);
    const runAction = vi.fn().mockResolvedValue({});
    const snapshot = {
      event: {
        event_id: "event-1",
        name: "Test event",
        status: "OPEN",
        low_stock_threshold: 5,
        notification_team_id: null,
        archived_at: null,
      },
      event_history: [],
      locations: [],
      products: [],
      current_user: { user_id: "admin-1" },
    };

    render(
      <Setup
        snapshot={snapshot}
        eventId="event-1"
        canManageEvents
        canManageStock
        canManageTeams
        isAdmin
        runAction={runAction}
        refresh={vi.fn()}
      />,
    );

    fireEvent.change(screen.getByPlaceholderText("Team name"), {
      target: { value: "Stock Room" },
    });
    fireEvent.click(
      screen.getByRole("checkbox", {
        name: "Manage products, locations, and opening stock",
      }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Create team" }));

    await waitFor(() => {
      expect(runAction).toHaveBeenCalledWith(
        "/api/teams",
        {
          method: "POST",
          body: {
            name: "Stock Room",
            description: "",
            permissions: ["MANAGE_STOCK"],
          },
        },
        "Team created",
      );
    });
  });
});
