/* Authentication screens and sign-in utilities for event setup and user access. */

import { useEffect, useRef, useState } from "react";
import { BrowserMultiFormatReader } from "@zxing/browser";
import { request } from "../lib/api.js";

export function Label({ children, htmlFor }) {
  return <label className="field-label" htmlFor={htmlFor}>{children}</label>;
}

export function Scanner({ onScan, onClose }) {
  const video = useRef(null);
  const scanHandler = useRef(onScan);
  const [error, setError] = useState("");

  useEffect(() => {
    scanHandler.current = onScan;
  }, [onScan]);

  useEffect(() => {
    const reader = new BrowserMultiFormatReader();
    let controls;

    reader
      .decodeFromVideoDevice(undefined, video.current, (result, scanError, activeControls) => {
        controls = activeControls;
        if (result) {
          scanHandler.current(result.getText());
          controls.stop();
        }
      })
      .then((started) => {
        controls = started;
      })
      .catch(() => {
        setError("Camera access needs permission and a secure connection (HTTPS or localhost).");
      });

    return () => controls?.stop();
  }, []);

  return (
    <div className="scanner-panel">
      <video
        ref={video}
        aria-label="Live camera preview for code scanning"
        muted
        playsInline
      />
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
      <button className="button" type="button" onClick={onClose}>Close scanner</button>
    </div>
  );
}

export function AuthScreen({ needsAdmin, needsEvent, onAuth }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      username: String(form.get("username")).trim(),
      password: String(form.get("password")),
    };
    const setupToken = String(form.get("setup_token") || "");

    setError("");
    setBusy(true);
    try {
      const response = await request(
        needsAdmin ? "/api/auth/bootstrap" : "/api/auth/login",
        {
          method: "POST",
          body,
          headers: needsAdmin ? { "X-Setup-Token": setupToken } : undefined,
        },
      );
      const result = await response.json();
      onAuth(result.user);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-screen">
      <form className="auth-card" onSubmit={submit}>
        <div className="brand-mark">S<span>.</span></div>
        <p className="eyebrow">{needsAdmin ? "INITIAL SETUP" : "EVENT CONTROL"}</p>
        <h1>{needsAdmin ? "Create your administrator" : "Sign in to Stockroom"}</h1>
        <p className="muted">
          {needsAdmin
            ? "Create your administrator account."
            : "Use your staff account to access event stock."}
        </p>
        {needsAdmin && (
          <>
            <Label htmlFor="setupToken">One-time setup token</Label>
            <input
              id="setupToken"
              name="setup_token"
              type="password"
              required
              minLength="32"
              autoComplete="off"
            />
          </>
        )}
        <Label htmlFor="username">Username</Label>
        <input id="username" name="username" required autoComplete="username" />
        <Label htmlFor="password">Password (at least 10 characters)</Label>
        <input
          id="password"
          name="password"
          type="password"
          required
          minLength="10"
          autoComplete={needsAdmin ? "new-password" : "current-password"}
        />
        {error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}
        <button className="button primary full-button" disabled={busy}>
          {busy ? "Please wait…" : needsAdmin ? "Create administrator" : "Sign in"}
        </button>
      </form>
    </main>
  );
}
