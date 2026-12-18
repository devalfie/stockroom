/* Initial setup wizard for creating teams, users, and event bootstrap data. */

import { useEffect, useState } from "react";
import { Label } from "./Auth.jsx";
import { FormDialog } from "./Shared.jsx";
import { request } from "../lib/api.js";

const TEAM_PERMISSIONS = [
  "VIEW_EVENTS",
  "MANAGE_EVENTS",
  "VIEW_REPORTS",
  "MANAGE_STOCK",
  "RECORD_ACTIVITY",
  "VIEW_NOTIFICATIONS",
  "RECEIVE_NOTIFICATIONS",
];
const TEAM_PERMISSION_LABELS = {
  VIEW_EVENTS: "View events and stock",
  MANAGE_EVENTS: "Create, close, and archive events",
  VIEW_REPORTS: "Download event reports",
  MANAGE_STOCK: "Manage products, locations, and opening stock",
  RECORD_ACTIVITY: "Record transfers, sales, and requests",
  VIEW_NOTIFICATIONS: "View stock request notifications",
  RECEIVE_NOTIFICATIONS: "Receive stock request notifications",
};

export function Setup({
  snapshot,
  eventId,
  canManageEvents,
  canManageStock,
  canManageTeams,
  isAdmin,
  runAction,
  refresh,
}) {
  const [users, setUsers] = useState([]);
  const [teams, setTeams] = useState([]);
  const [usersError, setUsersError] = useState("");
  const [dialog, setDialog] = useState(null);
  const [editingTeamId, setEditingTeamId] = useState("");
  const [teamName, setTeamName] = useState("");
  const [teamDescription, setTeamDescription] = useState("");
  const [teamPermissions, setTeamPermissions] = useState([]);
  useEffect(() => {
    if (!canManageTeams) return;
    let live = true;
    const userRequest = request("/api/users");
    Promise.all([userRequest, request("/api/teams")])
      .then(async ([usersResponse, teamsResponse]) => [
        await usersResponse.json(),
        await teamsResponse.json(),
      ])
      .then(([accounts, teamList]) => {
        if (live) {
          setUsers(accounts);
          setTeams(teamList);
          setUsersError("");
        }
      })
      .catch((error) => {
        if (live) setUsersError(error.message);
      });
    return () => {
      live = false;
    };
  }, [canManageTeams, isAdmin, snapshot]);
  async function addLocation(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const response = await runAction(
      `/api/events/${eventId}/locations`,
      {
        method: "POST",
        body: { location_id: form.get("location_id"), name: form.get("name") },
      },
      "Location added",
    );
    if (response) formElement.reset();
  }
  async function editLocation(location) {
    setDialog({
      title: `Edit ${location.name}`,
      fields: [
        {
          name: "name",
          label: "Location name",
          required: true,
          value: location.name,
        },
      ],
      onSubmit: async ({ name }) =>
        Boolean(
          await runAction(
            `/api/events/${eventId}/locations/${encodeURIComponent(location.location_id)}`,
            { method: "PATCH", body: { name: name.trim() } },
            "Location updated",
          ),
        ),
    });
  }
  async function opening(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    await runAction(
      `/api/events/${eventId}/opening-stock`,
      {
        method: "PUT",
        body: {
          location_id: form.get("location_id"),
          sku: form.get("sku"),
          quantity: Number(form.get("quantity")),
        },
      },
      "Opening stock saved",
    );
  }
  async function addUser(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const response = await runAction(
      "/api/users",
      {
        method: "POST",
        body: {
          username: form.get("username"),
          password: form.get("password"),
          role: form.get("role"),
          team_id: form.get("team_id") || null,
        },
      },
      "Staff account created",
    );
    if (response) {
      const result = await request("/api/users");
      setUsers(await result.json());
      formElement.reset();
    }
  }
  async function addTeam(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const path = editingTeamId
      ? `/api/teams/${editingTeamId}`
      : "/api/teams";
    const response = await runAction(
      path,
      {
        method: editingTeamId ? "PATCH" : "POST",
        body: {
          name: teamName,
          description: teamDescription,
          permissions: teamPermissions,
        },
      },
      editingTeamId ? "Team updated" : "Team created",
    );
    if (response) {
      const result = await request("/api/teams");
      setTeams(await result.json());
      formElement.reset();
      setEditingTeamId("");
      setTeamName("");
      setTeamDescription("");
      setTeamPermissions([]);
    }
  }
  async function assignTeam(userId, teamId) {
    await runAction(
      `/api/users/${userId}/team`,
      { method: "PATCH", body: { team_id: teamId || null } },
      "User team updated",
    );
    const result = await request("/api/users");
    setUsers(await result.json());
  }
  return (
    <>
      {dialog && <FormDialog dialog={dialog} onClose={() => setDialog(null)} />}
      <section className="panel settings-panel">
        <header className="panel-heading">
          <div>
            <h2>Event settings</h2>
            <p>
              {snapshot.event.name} · stock ledger is locked once activity
              starts. Closed events allow reports and closing counts only;
              archived events are read-only.
            </p>
          </div>
        </header>
        {canManageEvents && (
          <>
            <div className="chip-list">
              <span>
                Status: <strong>{snapshot.event.status}</strong>
              </span>
              {snapshot.event.archived_at && <span>Archived</span>}
            </div>
            {!snapshot.event.archived_at && (
              <>
                <form
                  className="inline-form"
                  onSubmit={async (event) => {
                    event.preventDefault();
                    const nextStatus =
                      snapshot.event.status === "OPEN" ? "CLOSED" : "OPEN";
                    if (
                      nextStatus === "CLOSED" &&
                      !window.confirm(
                        "Close this event? New stock activity and setup changes will be disabled. Reports and closing counts will remain available.",
                      )
                    ) {
                      return;
                    }
                    await runAction(
                      `/api/events/${eventId}/status`,
                      { method: "PATCH", body: { status: nextStatus } },
                      `Event marked ${nextStatus}`,
                    );
                    refresh();
                  }}
                >
                  <button className="button primary" type="submit">
                    {snapshot.event.status === "OPEN"
                      ? "Close event"
                      : "Reopen event"}
                  </button>
                </form>
                {snapshot.event.status === "OPEN" && (
                  <>
                    <form
                      className="inline-form"
                      onSubmit={async (event) => {
                        event.preventDefault();
                        const quantity = Number(
                          new FormData(event.currentTarget).get("quantity"),
                        );
                        await runAction(
                          `/api/events/${eventId}/low-stock-threshold`,
                          { method: "PATCH", body: { quantity } },
                          "Low-stock threshold updated",
                        );
                      }}
                    >
                      <div>
                        <Label htmlFor="low-stock-threshold">
                          Low-stock threshold (units)
                        </Label>
                        <input
                          id="low-stock-threshold"
                          name="quantity"
                          type="number"
                          min="0"
                          defaultValue={snapshot.event.low_stock_threshold}
                        />
                      </div>
                      <button className="button primary">Save threshold</button>
                    </form>
                    <form
                      className="inline-form"
                      onSubmit={async (event) => {
                        event.preventDefault();
                        const teamId = new FormData(event.currentTarget).get("team_id");
                        await runAction(
                          `/api/events/${eventId}/notification-team`,
                          {
                            method: "PATCH",
                            body: { team_id: teamId || null },
                          },
                          "Request notification team updated",
                        );
                      }}
                    >
                      <div>
                        <Label htmlFor="notification-team">
                          Team for stock request notifications
                        </Label>
                        <select
                          id="notification-team"
                          name="team_id"
                          defaultValue={snapshot.event.notification_team_id || ""}
                        >
                          <option value="">All notification-enabled users</option>
                          {teams.map((team) => (
                            <option key={team.team_id} value={team.team_id}>
                              {team.name}
                            </option>
                          ))}
                        </select>
                      </div>
                      <button className="button primary">Save team</button>
                    </form>
                  </>
                )}
                {snapshot.event.status === "CLOSED" && (
                  <button
                    className="button"
                    type="button"
                    onClick={() => {
                      if (!window.confirm("Archive this closed event? It will stay available for reports but become read-only.")) {
                        return;
                      }
                      runAction(
                        `/api/events/${eventId}/archive`,
                        { method: "POST" },
                        "Event archived",
                      );
                    }}
                  >
                    Archive event
                  </button>
                )}
              </>
            )}
          </>
        )}
        {canManageEvents && snapshot.event_history?.length > 0 && (
          <div className="notification-list">
            <h3>Event lifecycle history</h3>
            {snapshot.event_history.map((entry, index) => (
              <div className="notification-row" key={`${entry.action}-${entry.created_at}-${index}`}>
                <strong>{entry.action}</strong>
                <span>{entry.actor}</span>
                <small>{new Date(entry.created_at).toLocaleString()}</small>
              </div>
            ))}
          </div>
        )}
      </section>
      {canManageStock && snapshot.event.status === "OPEN" && !snapshot.event.archived_at && (
        <section className="panel settings-panel">
          <header className="panel-heading">
            <div>
              <h2>Locations</h2>
              <p>Reusable stock locations for this event.</p>
            </div>
          </header>
          <form className="inline-form" onSubmit={addLocation}>
            <div>
              <Label htmlFor="new-location-code">Location code</Label>
              <input
                id="new-location-code"
                name="location_id"
                placeholder="e.g. STAND1"
                required
              />
            </div>
            <div>
              <Label htmlFor="new-location-name">Display name</Label>
              <input
                id="new-location-name"
                name="name"
                placeholder="e.g. Arena stand"
                required
              />
            </div>
            <button className="button primary">Add location</button>
          </form>
          <div className="chip-list">
            {snapshot.locations.map((location) => (
              <span key={location.location_id}>
                {location.location_id} · {location.name}
                {canManageStock && (
                  <button
                    className="text-button"
                    onClick={() => editLocation(location)}
                  >
                    Edit
                  </button>
                )}
              </span>
            ))}
          </div>
        </section>
      )}
      {canManageStock && snapshot.event.status === "OPEN" && !snapshot.event.archived_at && (
        <section className="panel settings-panel">
          <header className="panel-heading">
            <div>
              <h2>Opening stock</h2>
              <p>
                Set initial quantities before the first request, transfer, or
                sale.
              </p>
            </div>
          </header>
          <form className="inline-form" onSubmit={opening}>
            <div>
              <Label htmlFor="opening-stock-location">Location</Label>
              <select id="opening-stock-location" name="location_id" required>
                {snapshot.locations.map((location) => (
                  <option key={location.location_id} value={location.location_id}>
                    {location.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="opening-stock-product">Product</Label>
              <select id="opening-stock-product" name="sku" required>
                {snapshot.products.map((product) => (
                  <option key={product.sku} value={product.sku}>
                    {product.name} · {product.variant}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="opening-stock-quantity">Quantity</Label>
              <input
                id="opening-stock-quantity"
                name="quantity"
                type="number"
                min="0"
                step="1"
                required
              />
            </div>
            <button className="button primary">Set opening stock</button>
          </form>
        </section>
      )}
      {canManageTeams && (
        <>
          <section className="panel settings-panel">
            <header className="panel-heading">
              <div>
                <h2>Teams</h2>
                <p>
                  Grant a Team the tasks it needs, then assign users. Team access
                  adds to role access; it does not remove it.
                </p>
              </div>
            </header>
            <form className="form-stack" onSubmit={addTeam}>
              <div className="inline-form">
                <div>
                  <Label htmlFor="team-name">Team name</Label>
                  <input
                    id="team-name"
                    name="name"
                    placeholder="Team name"
                    value={teamName}
                    onChange={(event) => setTeamName(event.target.value)}
                    required
                  />
                </div>
                <div>
                  <Label htmlFor="team-description">Team description</Label>
                  <input
                    id="team-description"
                    name="description"
                    placeholder="Team description"
                    value={teamDescription}
                    onChange={(event) => setTeamDescription(event.target.value)}
                  />
                </div>
              </div>
              <div className="permission-grid">
                {TEAM_PERMISSIONS.map((permission) => (
                  <label key={permission}>
                    <input
                      type="checkbox"
                      checked={teamPermissions.includes(permission)}
                      onChange={(event) => {
                        setTeamPermissions((current) =>
                          event.target.checked
                            ? [...current, permission]
                            : current.filter((value) => value !== permission),
                        );
                      }}
                    />
                    {TEAM_PERMISSION_LABELS[permission]}
                  </label>
                ))}
              </div>
              <div className="dialog-actions">
                {editingTeamId && (
                  <button
                    className="button"
                    type="button"
                    onClick={() => {
                      setEditingTeamId("");
                      setTeamName("");
                      setTeamDescription("");
                      setTeamPermissions([]);
                    }}
                  >
                    Cancel edit
                  </button>
                )}
                <button className="button primary">
                  {editingTeamId ? "Save team" : "Create team"}
                </button>
              </div>
            </form>
            <div className="chip-list">
              {teams.map((team) => (
                <div key={team.team_id} className="team-card">
                  <strong>{team.name}</strong>
                  <small>{team.description || "No description"}</small>
                  <div className="chip-list">
                    {(team.permissions || []).map((permission) => (
                      <span key={`${team.team_id}-${permission}`}>
                        {TEAM_PERMISSION_LABELS[permission]}
                      </span>
                    ))}
                  </div>
                  <button
                    className="text-button"
                    type="button"
                    onClick={() => {
                      setEditingTeamId(team.team_id);
                      setTeamName(team.name);
                      setTeamDescription(team.description || "");
                      setTeamPermissions(team.permissions || []);
                    }}
                  >
                    Edit team
                  </button>
                </div>
              ))}
            </div>
          </section>
          <section className="panel settings-panel">
            <header className="panel-heading">
              <div>
                <h2>Staff accounts</h2>
                <p>
                  Local accounts with administrator, manager, or staff
                  permissions.
                </p>
              </div>
            </header>
            {isAdmin ? (
              <form className="inline-form" onSubmit={addUser}>
                <div>
                  <Label htmlFor="staff-username">Username</Label>
                  <input id="staff-username" name="username" placeholder="Username" required />
                </div>
                <div>
                  <Label htmlFor="staff-password">Temporary password</Label>
                  <input
                    id="staff-password"
                    name="password"
                    type="password"
                    minLength="10"
                    placeholder="10+ characters"
                    required
                  />
                </div>
                <div>
                  <Label htmlFor="staff-role">Role</Label>
                  <select id="staff-role" name="role">
                    <option>STAFF</option>
                    <option>MANAGER</option>
                    <option>ADMIN</option>
                  </select>
                </div>
                <div>
                  <Label htmlFor="staff-team">Team</Label>
                  <select id="staff-team" name="team_id">
                    <option value="">No team</option>
                    {teams.map((team) => (
                      <option key={team.team_id} value={team.team_id}>
                        {team.name}
                      </option>
                    ))}
                  </select>
                </div>
                <button className="button primary">Create account</button>
              </form>
            ) : (
              <p className="muted">
                Assign existing accounts to Teams here. An administrator
                creates or disables accounts.
              </p>
            )}
            {usersError && (
              <p className="error-message" role="alert">
                {usersError}
              </p>
            )}
            <div className="user-list">
              {users.map((account) => (
                <div key={account.user_id}>
                  <strong>{account.username}</strong>
                  <span>{account.role}</span>
                  <span>{account.active ? "Active" : "Disabled"}</span>
                  <select
                    aria-label={`Team for ${account.username}`}
                    value={account.team_id || ""}
                    onChange={(event) => assignTeam(account.user_id, event.target.value)}
                  >
                    <option value="">No team</option>
                    {teams.map((team) => (
                      <option key={team.team_id} value={team.team_id}>
                        {team.name}
                      </option>
                    ))}
                  </select>
                  {isAdmin && account.user_id !== snapshot.current_user.user_id && (
                    <button
                      className="text-button"
                      onClick={async () => {
                        await runAction(
                          `/api/users/${account.user_id}/active?active=${!account.active}`,
                          { method: "PATCH" },
                          "Account status updated",
                        );
                        refresh();
                      }}
                    >
                      {account.active ? "Disable" : "Enable"}
                    </button>
                  )}
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </>
  );
}
