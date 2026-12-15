/**
 * frontend/src/components/InteractionGuard.jsx
 * Global UI Interaction Guard:
 * - Disables right-click context menus across the application
 * - Disables copy, cut, paste, and drag-selection events
 * - Disables text selection highlighting outside editable <input>/<textarea> controls
 * - Blocks Ctrl/Cmd+C/V/X/A and Shift+Insert / Ctrl+Insert clipboard shortcuts
 *   while preserving normal typing and navigation inside form fields.
 */
import { useEffect } from "react";

function isEditableTarget(target) {
  if (!target) return false;
  const el = target.nodeType === 3 ? target.parentElement : target;
  if (!el || typeof el.closest !== "function") return false;
  const matched = el.closest("input, textarea");
  if (!matched) return false;
  if (matched.tagName === "INPUT") {
    const type = (matched.getAttribute("type") || "text").toLowerCase();
    if (["checkbox", "radio", "button", "submit", "reset", "file"].includes(type)) {
      return false;
    }
  }
  return !matched.disabled && !matched.readOnly;
}

export default function InteractionGuard() {
  useEffect(() => {
    const handleContextMenu = (e) => {
      e.preventDefault();
    };

    const handleClipboardBlock = (e) => {
      e.preventDefault();
    };

    const handleDragStart = (e) => {
      e.preventDefault();
    };

    const handleSelectStart = (e) => {
      if (!isEditableTarget(e.target)) {
        e.preventDefault();
      }
    };

    const handleKeyDown = (e) => {
      const key = (e.key || "").toLowerCase();
      if ((e.ctrlKey || e.metaKey) && ["c", "v", "x", "a"].includes(key)) {
        e.preventDefault();
        return;
      }
      if ((e.ctrlKey || e.shiftKey) && key === "insert") {
        e.preventDefault();
      }
    };

    document.addEventListener("contextmenu", handleContextMenu);
    document.addEventListener("copy", handleClipboardBlock);
    document.addEventListener("cut", handleClipboardBlock);
    document.addEventListener("paste", handleClipboardBlock);
    document.addEventListener("dragstart", handleDragStart);
    document.addEventListener("selectstart", handleSelectStart);
    document.addEventListener("keydown", handleKeyDown);

    return () => {
      document.removeEventListener("contextmenu", handleContextMenu);
      document.removeEventListener("copy", handleClipboardBlock);
      document.removeEventListener("cut", handleClipboardBlock);
      document.removeEventListener("paste", handleClipboardBlock);
      document.removeEventListener("dragstart", handleDragStart);
      document.removeEventListener("selectstart", handleSelectStart);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, []);

  return null;
}
