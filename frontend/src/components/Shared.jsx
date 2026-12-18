/* Shared UI primitives and dialogs reused across the stockroom views. */

import { useEffect, useRef, useState } from "react";
import { Label } from "./Auth.jsx";

export { Label };

export function Modal({ title, children, onClose, busy = false, className = "" }) {
  const dialogRef = useRef(null);
  const returnFocusRef = useRef(document.activeElement);
  const onCloseRef = useRef(onClose);
  const busyRef = useRef(busy);
  onCloseRef.current = onClose;
  busyRef.current = busy;

  useEffect(() => {
    const dialog = dialogRef.current;
    const focusableSelector =
      'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
    const focusableElements = () =>
      Array.from(dialog.querySelectorAll(focusableSelector)).filter(
        (element) =>
          !element.hidden &&
          element.getAttribute("aria-hidden") !== "true" &&
          getComputedStyle(element).visibility !== "hidden",
      );
    const initialFocus = dialog.contains(document.activeElement)
      ? document.activeElement
      : dialog.querySelector("[data-initial-focus]") ||
        focusableElements()[0] ||
        dialog;
    initialFocus.focus();

    function handleKeyDown(event) {
      if (event.key === "Escape") {
        event.preventDefault();
        if (!busyRef.current) onCloseRef.current();
        return;
      }
      if (event.key !== "Tab") return;

      const items = focusableElements();
      if (!items.length) {
        event.preventDefault();
        dialog.focus();
      } else if (event.shiftKey && document.activeElement === items[0]) {
        event.preventDefault();
        items.at(-1).focus();
      } else if (!event.shiftKey && document.activeElement === items.at(-1)) {
        event.preventDefault();
        items[0].focus();
      }
    }

    dialog.addEventListener("keydown", handleKeyDown);
    return () => {
      dialog.removeEventListener("keydown", handleKeyDown);
      const returnFocus = returnFocusRef.current;
      if (returnFocus instanceof HTMLElement && returnFocus.isConnected) {
        returnFocus.focus();
      }
    };
  }, []);

  return (
    <div
      className="modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <section
        ref={dialogRef}
        className={`modal-card ${className}`.trim()}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
      >
        {children}
      </section>
    </div>
  );
}

export function Stat({ title, value, caption }) {
  return (
    <article className="stat-card">
      <p>{title}</p>
      <strong>{Number(value).toLocaleString()}</strong>
      <small>{caption}</small>
    </article>
  );
}

export function FormDialog({ dialog, onClose }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const values = Object.fromEntries(new FormData(event.currentTarget));
      if (await dialog.onSubmit(values)) onClose();
    } catch (submitError) {
      setError(submitError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={dialog.title} onClose={onClose} busy={busy} className="form-dialog">
      <header className="panel-heading">
        <h2>{dialog.title}</h2>
        <button
          className="close-flash"
          type="button"
          aria-label="Close dialog"
          onClick={onClose}
        >
          <span aria-hidden="true">×</span>
        </button>
      </header>
      <form className="form-stack" onSubmit={submit}>
        {dialog.fields.map((field) => (
          <div key={field.name}>
            <Label htmlFor={`dialog-${field.name}`}>{field.label}</Label>
            <input
              id={`dialog-${field.name}`}
              name={field.name}
              type={field.type || "text"}
              defaultValue={field.value ?? ""}
              required={field.required}
              maxLength={field.maxLength}
              data-initial-focus={field === dialog.fields[0] ? "" : undefined}
            />
          </div>
        ))}
        {error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}
        <div className="dialog-actions">
          <button
            className="button"
            type="button"
            onClick={onClose}
            disabled={busy}
          >
            Cancel
          </button>
          <button className="button primary" type="submit" disabled={busy}>
            {busy ? "Saving…" : "Save"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
