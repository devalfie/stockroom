/* HTTP helper for authenticated API calls and consistent JSON/error handling. */

export const EVENT_STORAGE_KEY = "stockroom-current-event";

const API_BASE_URL = import.meta.env.VITE_API_URL || "";

// Shared HTTP helper that automatically serialises JSON payloads and surfaces backend errors.
export async function request(path, options = {}) {
  const headers = new Headers(options.headers || {});

  if (
    options.body &&
    !(options.body instanceof Blob) &&
    typeof options.body !== "string"
  ) {
    headers.set("Content-Type", "application/json");
    options = { ...options, body: JSON.stringify(options.body) };
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {
      // Non-JSON server errors retain their HTTP status message.
    }
    throw new Error(detail);
  }
  return response;
}
