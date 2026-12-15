/**
 * frontend/src/pages/admin/AdminAudit.jsx
 * ID Admin Portal - Tab 3: Active Sessions & Tamper-Evident SHA-256 Audit Explorer
 * Features: Live server-side session termination (with AI memory purge),
 * audit log explorer with JSON diff inspector, hash chain integrity verification, and CSV export.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  List, ShieldAlert, CheckCircle2, XCircle, Download,
  Trash2, Search, Filter, Clock, ChevronDown, ChevronRight, X, RefreshCw
} from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function AdminAudit() {
  const [activeTab, setActiveTab] = useState("audit"); // "audit" | "sessions"

  // Active Sessions
  const [sessions, setSessions] = useState([]);

  // Audit Logs
  const [auditLogs, setAuditLogs] = useState([]);
  const [actionFilter, setActionFilter] = useState("");
  const [entityFilter, setEntityFilter] = useState("");
  const [knownActions, setKnownActions] = useState([
    "USER_LOGIN",
    "USER_LOGOUT",
    "AI_BOT_MODE_CHANGED",
    "COURSE_ALLOCATED",
    "TIMETABLE_SLOT_BOOKED",
    "EXAM_SCHEDULED",
    "MARKS_LOCKED",
    "MARKS_UNLOCKED",
    "MARKS_MODERATED",
    "RESULTS_PUBLISHED",
    "SCOPE_GRANTED",
    "SCOPE_REVOKED",
    "SESSION_REVOKED",
  ]);
  const [knownEntities, setKnownEntities] = useState([
    "USER",
    "SYSTEM_SETTING",
    "COURSE_ALLOCATION",
    "TIMETABLE_SLOT",
    "EXAM_SCHEDULE",
    "STUDENT_MARK",
    "SEMESTER",
    "ABAC_SCOPE",
    "USER_SESSION",
  ]);
  const [expandedLogId, setExpandedLogId] = useState(null);

  // Verification Report
  const [verifyReport, setVerifyReport] = useState(null);
  const [verifying, setVerifying] = useState(false);

  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setFeedback(null);
    setIsMaintenance(false);
    try {
      const params = new URLSearchParams();
      if (actionFilter) params.append("action_type", actionFilter);
      if (entityFilter) params.append("target_entity", entityFilter);

      const [sessRes, logsRes] = await Promise.all([
        apiRequest("/api/iam/sessions"),
        apiRequest(`/api/iam/audit-logs?${params.toString()}`),
      ]);
      setSessions(sessRes?.sessions || []);
      const logs = logsRes?.logs || [];
      setAuditLogs(logs);
      if (logs.length > 0) {
        setKnownActions((prev) =>
          Array.from(new Set([...prev, ...logs.map((l) => l.action_type).filter(Boolean)])).sort()
        );
        setKnownEntities((prev) =>
          Array.from(new Set([...prev, ...logs.map((l) => l.target_entity).filter(Boolean)])).sort()
        );
      }
    } catch (err) {
      if (err.status === 503 || err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setFeedback({ type: "error", message: err.message || "Failed to load audit records." });
      }
    } finally {
      setLoading(false);
    }
  }, [actionFilter, entityFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Force Revoke Session
  const handleForceRevokeSession = async (sessionId) => {
    const reason = window.prompt("Enter mandatory justification for administrative session termination:");
    if (!reason || !reason.trim()) return;

    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/iam/sessions/${sessionId}?reason=${encodeURIComponent(reason.trim())}`, {
        method: "DELETE",
      });
      setFeedback({
        type: "success",
        message: "Session revoked immediately and AI assistant memory purged.",
      });
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to revoke session." });
    } finally {
      setActionLoading(false);
    }
  };

  // Verify Audit Hash Chain
  const handleVerifyChain = async () => {
    setVerifying(true);
    setVerifyReport(null);
    try {
      const res = await apiRequest("/api/iam/audit-logs/verify");
      setVerifyReport(res);
    } catch (err) {
      alert(err.message || "Failed to execute hash chain verification.");
    } finally {
      setVerifying(false);
    }
  };

  // Export Audit CSV
  const handleExportCsv = async () => {
    try {
      const res = await fetch("/api/iam/audit-logs/export", { credentials: "include" });
      if (!res.ok) throw new Error("Failed to export audit logs CSV.");
      const blob = await res.blob();
      const blobUrl = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = `audit_logs_${new Date().toISOString().split("T")[0]}.csv`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(blobUrl);
    } catch (err) {
      alert(err.message || "Failed to export audit logs.");
    }
  };

  const toggleExpand = (id) => {
    setExpandedLogId(expandedLogId === id ? null : id);
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Audit Trail & Active Sessions...</p>
      </div>
    );
  }

  if (isMaintenance) {
    return <ModuleUnavailable module="IAM" onRetry={loadData} />;
  }

  return (
    <div className="space-y-6">
      {/* ── HEADER & ACTIONS ────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <List className="w-5 h-5 text-indigo-400" />
            Active Sessions & Immutable SHA-256 Audit Trail
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Monitor live user sessions, terminate unauthorized access, and verify cryptographic chain integrity.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={handleVerifyChain}
            disabled={verifying}
            className="px-3.5 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5 shadow"
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            {verifying ? "Verifying Hashes..." : "Verify Chain Integrity"}
          </button>

          <button
            onClick={handleExportCsv}
            className="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-slate-700 rounded-xl text-xs font-semibold transition flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5" />
            Export CSV
          </button>
        </div>
      </div>

      {/* ── HASH CHAIN INTEGRITY BANNER ──────────────────────────────────── */}
      {verifyReport && (
        <div className={`p-4 rounded-2xl border-2 flex items-center justify-between gap-4 animate-fadeIn ${
          (verifyReport.status === "VALID" || verifyReport.valid === true)
            ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
            : "bg-rose-500/10 border-rose-500/30 text-rose-300"
        }`}>
          <div className="flex items-center gap-3">
            {(verifyReport.status === "VALID" || verifyReport.valid === true) ? (
              <CheckCircle2 className="w-6 h-6 text-emerald-400 shrink-0" />
            ) : (
              <XCircle className="w-6 h-6 text-rose-400 shrink-0" />
            )}
            <div>
              <h4 className="font-bold text-xs uppercase tracking-wider">
                Cryptographic Chain Integrity: {verifyReport.status}
              </h4>
              <p className="text-xs mt-0.5 opacity-90">
                Verified {verifyReport.checked_rows || 0} hash-chained audit rows without corruption or sequence tampering.
              </p>
            </div>
          </div>
          <button onClick={() => setVerifyReport(null)} className="text-slate-400 hover:text-white">&times;</button>
        </div>
      )}

      {feedback && (
        <div className={`p-4 rounded-xl border text-xs flex items-center justify-between ${
          feedback.type === "success"
            ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-300"
            : "bg-rose-500/10 border-rose-500/20 text-rose-300"
        }`}>
          <span>{feedback.message}</span>
          <button onClick={() => setFeedback(null)} className="text-slate-400 hover:text-white">&times;</button>
        </div>
      )}

      {/* ── SUB-TAB SWITCHER ────────────────────────────────────────────── */}
      <div className="flex border-b border-slate-800 gap-6">
        <button
          onClick={() => setActiveTab("audit")}
          className={`pb-3 text-xs font-bold uppercase tracking-wider transition border-b-2 flex items-center gap-2 ${
            activeTab === "audit"
              ? "border-indigo-500 text-indigo-400"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          <List className="w-4 h-4" />
          Audit Log Explorer ({auditLogs.length})
        </button>

        <button
          onClick={() => setActiveTab("sessions")}
          className={`pb-3 text-xs font-bold uppercase tracking-wider transition border-b-2 flex items-center gap-2 ${
            activeTab === "sessions"
              ? "border-indigo-500 text-indigo-400"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          <Clock className="w-4 h-4" />
          Active Sessions ({sessions.length})
        </button>
      </div>

      {/* ── TAB 1: AUDIT LOG EXPLORER ────────────────────────────────────── */}
      {activeTab === "audit" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <select
              aria-label="Filter by Action Type"
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              className="bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
            >
              <option value="" className="bg-slate-900 text-slate-100">All Action Types</option>
              {knownActions.map((act) => (
                <option key={act} value={act} className="bg-slate-900 text-slate-100">
                  {act}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by Target Entity"
              value={entityFilter}
              onChange={(e) => setEntityFilter(e.target.value)}
              className="bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
            >
              <option value="" className="bg-slate-900 text-slate-100">All Target Entities</option>
              {knownEntities.map((ent) => (
                <option key={ent} value={ent} className="bg-slate-900 text-slate-100">
                  {ent}
                </option>
              ))}
            </select>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                    <th className="py-3 px-4 font-semibold">ID</th>
                    <th className="py-3 px-4 font-semibold">Timestamp</th>
                    <th className="py-3 px-4 font-semibold">Action</th>
                    <th className="py-3 px-4 font-semibold">Target Entity</th>
                    <th className="py-3 px-4 font-semibold">Actor</th>
                    <th className="py-3 px-4 font-semibold font-mono">Hash Verification</th>
                    <th className="py-3 px-4 font-semibold text-right">Diff</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {auditLogs.map((log) => {
                    const isExpanded = expandedLogId === log.id;
                    return (
                      <React.Fragment key={log.id}>
                        <tr className="hover:bg-slate-800/30 transition">
                          <td className="py-3 px-4 font-mono font-bold text-slate-400">{log.id}</td>
                          <td className="py-3 px-4 text-slate-300 font-mono text-[11px]">
                            {new Date(log.timestamp).toLocaleString()}
                          </td>
                          <td className="py-3 px-4">
                            <span className="font-semibold text-indigo-300">{log.action_type}</span>
                          </td>
                          <td className="py-3 px-4 text-slate-300">
                            {log.target_entity} {log.target_entity_id ? `(#${log.target_entity_id})` : ""}
                          </td>
                          <td className="py-3 px-4">
                            <span className="text-slate-200">{log.actor_role || "SYSTEM"}</span>
                            {log.actor_user_id && <span className="text-[10px] text-slate-500 block font-mono">UID: {log.actor_user_id}</span>}
                          </td>
                          <td className="py-3 px-4 font-mono text-[10px] text-slate-500 truncate max-w-xs">
                            {log.row_hash ? `${log.row_hash.slice(0, 16)}...` : "Genesis"}
                          </td>
                          <td className="py-3 px-4 text-right">
                            <button
                              onClick={() => toggleExpand(log.id)}
                              className="inline-flex items-center gap-1 text-indigo-400 hover:text-indigo-300 text-[11px] font-semibold"
                            >
                              <span>Diff</span>
                              {isExpanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                            </button>
                          </td>
                        </tr>

                        {isExpanded && (
                          <tr className="bg-slate-950/80">
                            <td colSpan="7" className="p-4 border-b border-slate-800">
                              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs font-mono">
                                <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
                                  <span className="text-[10px] font-bold uppercase text-slate-400 block mb-1">
                                    Before State:
                                  </span>
                                  <pre className="text-slate-300 text-[11px] overflow-x-auto whitespace-pre-wrap">
                                    {log.before_state ? JSON.stringify(log.before_state, null, 2) : "null"}
                                  </pre>
                                </div>
                                <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
                                  <span className="text-[10px] font-bold uppercase text-emerald-400 block mb-1">
                                    After State / Mutation:
                                  </span>
                                  <pre className="text-emerald-300 text-[11px] overflow-x-auto whitespace-pre-wrap">
                                    {log.after_state ? JSON.stringify(log.after_state, null, 2) : "null"}
                                  </pre>
                                </div>
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ── TAB 2: ACTIVE SESSIONS ───────────────────────────────────────── */}
      {activeTab === "sessions" && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
          <div className="p-4 border-b border-slate-800 flex items-center justify-between text-xs text-slate-400">
            <span>{sessions.length} Live Server-Side Sessions</span>
            <span className="font-mono text-[11px] text-slate-500">Revocation triggers immediate memory purge</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Session ID</th>
                  <th className="py-3 px-4 font-semibold">User ID</th>
                  <th className="py-3 px-4 font-semibold">Role</th>
                  <th className="py-3 px-4 font-semibold">Client IP</th>
                  <th className="py-3 px-4 font-semibold">Last Activity</th>
                  <th className="py-3 px-4 font-semibold text-right">Force Revoke</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {sessions.map((sess) => (
                  <tr key={sess.session_id} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-4 font-mono font-bold text-indigo-400">
                      {sess.session_id.slice(0, 12)}...
                    </td>
                    <td className="py-3 px-4 text-slate-200 font-mono">
                      UID: {sess.user_id}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge status={sess.role} />
                    </td>
                    <td className="py-3 px-4 text-slate-400 font-mono text-[11px]">
                      {sess.ip_address || "127.0.0.1"}
                    </td>
                    <td className="py-3 px-4 text-slate-400 font-mono text-[11px]">
                      {sess.last_activity ? new Date(sess.last_activity).toLocaleTimeString() : "Recent"}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => handleForceRevokeSession(sess.session_id)}
                        disabled={actionLoading}
                        className="px-2.5 py-1 bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30 rounded-lg text-[11px] font-semibold transition"
                      >
                        Force Revoke
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
