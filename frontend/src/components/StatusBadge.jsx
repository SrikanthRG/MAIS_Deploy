/**
 * frontend/src/components/StatusBadge.jsx
 * Standardized status indicators and attendance warning badges.
 */
import React from "react";

export default function StatusBadge({ status, type = "status" }) {
  if (status === null || status === undefined) return null;

  if (type === "attendance") {
    const num = parseFloat(status);
    const isDefaulter = num < 75.0;
    return (
      <span
        className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${
          isDefaulter
            ? "bg-red-500/10 text-red-400 border border-red-500/30"
            : "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
        }`}
      >
        {isDefaulter && (
          <span className="w-1.5 h-1.5 rounded-full bg-red-400 mr-1.5 animate-pulse" />
        )}
        {num.toFixed(1)}%
      </span>
    );
  }

  const s = String(status).toUpperCase().trim();

  // Green / Success
  if (["PAID", "APPROVED", "PUBLISHED", "COMPLETED", "ACTIVE", "ONLINE", "PASS", "PRESENT", "VERIFIED"].includes(s)) {
    return (
      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
        {s}
      </span>
    );
  }

  // Red / Danger
  if (["UNPAID", "REJECTED", "DISCONNECTED", "DEGRADED", "ARREAR", "ABSENT", "BLOCKED"].includes(s)) {
    return (
      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-rose-500/10 text-rose-400 border border-rose-500/20">
        {s}
      </span>
    );
  }

  // Amber / Warning / In-Progress
  if (["PARTIAL", "DRAFT", "SUBMITTED", "PENDING", "MAINTENANCE", "EXCUSED", "WITHHELD"].includes(s)) {
    return (
      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-amber-500/10 text-amber-400 border border-amber-500/20">
        {s}
      </span>
    );
  }

  // Blue / Info / Locked
  if (["LOCKED", "MODERATED", "WAIVED", "CORE", "ELECTIVE"].includes(s)) {
    return (
      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-sky-500/10 text-sky-400 border border-sky-500/20">
        {s}
      </span>
    );
  }

  // Default Gray
  return (
    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-700 text-slate-300 border border-slate-600">
      {s}
    </span>
  );
}
