import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Setup } from "../../frontend/src/components/Setup.jsx";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Event closing confirmation", () => {
  it("does not close the event when the manager cancels confirmation", () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const runAction = vi.fn();
    const refresh = vi.fn();

    render(
      <Setup
        snapshot={{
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
        }}
        eventId="event-1"
        canManageEvents
        canManageStock={false}
        canManageTeams={false}
        isAdmin={false}
        runAction={runAction}
        refresh={refresh}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Close event" }));

    expect(confirm).toHaveBeenCalledWith(
      "Close this event? New stock activity and setup changes will be disabled. Reports and closing counts will remain available.",
    );
    expect(runAction).not.toHaveBeenCalled();
    expect(refresh).not.toHaveBeenCalled();
  });
});
