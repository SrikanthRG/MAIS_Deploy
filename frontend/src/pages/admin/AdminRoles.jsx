/**
 * frontend/src/pages/admin/AdminRoles.jsx
 * ID Admin Portal - Tab 2: Role & ABAC Scope Authorization Matrix
 * Features: Role elevation with mandatory justification audit trail,
 * active scope inspection, granular scope granting with expiry, and scope revocation.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  Shield, KeyRound, AlertTriangle, CheckCircle2, PlusCircle,
  Trash2, Clock, User, X, RefreshCw, Layers, ListFilter
} from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function AdminRoles() {
  const [users, setUsers] = useState([]);
  const [selectedUserId, setSelectedUserId] = useState("");
  const [selectedUser, setSelectedUser] = useState(null);

  // Scopes
  const [scopes, setScopes] = useState([]);
  const [allScopes, setAllScopes] = useState([]);
  const [publicCourses, setPublicCourses] = useState([]);
  const [publicRooms, setPublicRooms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);
  const [activeTab, setActiveTab] = useState("matrix"); // "matrix" | "user"

  // Role Change Form
  const [newRole, setNewRole] = useState("STUDENT");
  const [roleReason, setRoleReason] = useState("");

  // Grant Scope Modal
  const [showScopeModal, setShowScopeModal] = useState(false);
  const [scopeForm, setScopeForm] = useState({
    scope_type: "DEPARTMENT",
    scope_value: "KPI",
    target_entity_id: "",
    expires_at: "",
    reason: "",
  });

  // Load All Institutional Scopes
  const loadAllScopes = useCallback(async () => {
    try {
      const res = await apiRequest("/api/iam/scopes");
      setAllScopes(res?.scopes || []);
    } catch (err) {
      console.warn("Failed to load all scopes", err);
    }
  }, []);

  // Load User List
  useEffect(() => {
    async function initUsers() {
      try {
        const res = await apiRequest("/api/iam/users?per_page=250");
        const list = res?.users || res?.items || [];
        setUsers(list);
        if (list.length > 0) {
          setSelectedUserId(String(list[0].id));
          setSelectedUser(list[0]);
          setNewRole(list[0].role_name || list[0].role || "STUDENT");
        }
      } catch (err) {
        setFeedback({ type: "error", message: err.message || "Failed to load users." });
      } finally {
        setLoading(false);
      }
    }
    initUsers();
    loadAllScopes();
    apiRequest("/api/academics/public/courses", { skipAuthRedirect: true })
      .then((res) => setPublicCourses(res?.courses || []))
      .catch(() => {});
    apiRequest("/api/academics/public/rooms", { skipAuthRedirect: true })
      .then((res) => setPublicRooms(res?.rooms || []))
      .catch(() => {});
  }, [loadAllScopes]);

  // Fetch Scopes for Selected User
  const loadUserScopes = useCallback(async () => {
    if (!selectedUserId) return;
    try {
      const res = await apiRequest(`/api/iam/users/${selectedUserId}/scopes`);
      setScopes(res?.scopes || []);
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to load user scopes." });
    }
  }, [selectedUserId]);

  useEffect(() => {
    loadUserScopes();
  }, [loadUserScopes]);

  const handleSelectUser = (userId) => {
    setSelectedUserId(userId);
    const u = users.find((usr) => String(usr.id) === String(userId));
    setSelectedUser(u);
    setNewRole(u?.role_name || u?.role || "STUDENT");
    setRoleReason("");
    setFeedback(null);
  };

  // Update Role
  const handleUpdateRole = async (e) => {
    e.preventDefault();
    if (!selectedUserId || !roleReason.trim()) return;
    setActionLoading(true);
    setFeedback(null);

    try {
      await apiRequest(`/api/iam/users/${selectedUserId}/role`, {
        method: "PATCH",
        body: {
          role_name: newRole,
          reason: roleReason.trim(),
        },
      });
      setFeedback({
        type: "success",
        message: `Role for ${selectedUser?.institutional_id} updated to ${newRole}. Active sessions revoked.`,
      });
      setRoleReason("");
      // Refresh user list
      const uRes = await apiRequest("/api/iam/users?per_page=250");
      setUsers(uRes?.users || uRes?.items || []);
      await loadAllScopes();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to update role." });
    } finally {
      setActionLoading(false);
    }
  };

  // Grant New Scope
  const handleGrantScope = async (e) => {
    e.preventDefault();
    if (!selectedUserId || !scopeForm.reason.trim()) return;
    setActionLoading(true);
    setFeedback(null);

    const sVal = (scopeForm.scope_value || scopeForm.target_entity_id || "ALL").trim();

    try {
      await apiRequest(`/api/iam/users/${selectedUserId}/scopes`, {
        method: "POST",
        body: {
          scope_type: scopeForm.scope_type,
          scope_value: sVal,
          target_entity_id: scopeForm.target_entity_id ? parseInt(scopeForm.target_entity_id, 10) : undefined,
          expires_at: scopeForm.expires_at || undefined,
          reason: scopeForm.reason.trim(),
        },
      });
      setFeedback({ type: "success", message: `Scope ${scopeForm.scope_type} (${sVal}) granted successfully.` });
      setShowScopeModal(false);
      setScopeForm({ scope_type: "DEPARTMENT", scope_value: "KPI", target_entity_id: "", expires_at: "", reason: "" });
      await loadUserScopes();
      await loadAllScopes();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to grant scope." });
    } finally {
      setActionLoading(false);
    }
  };

  // Revoke Scope
  const handleRevokeScope = async (userId, scopeId) => {
    const reason = window.prompt("Enter mandatory audit reason for revoking this scope:");
    if (!reason || !reason.trim()) return;

    try {
      await apiRequest(`/api/iam/users/${userId}/scopes/${scopeId}?reason=${encodeURIComponent(reason.trim())}`, {
        method: "DELETE",
      });
      setFeedback({ type: "success", message: "Scope revoked successfully." });
      await loadUserScopes();
      await loadAllScopes();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to revoke scope." });
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Authorization Matrix...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* ── HEADER & ACTIONS ──────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Shield className="w-5 h-5 text-indigo-400" />
            Role Assignment & ABAC Scope Authorization Matrix
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Administer institutional roles, inspect system-wide authorization scopes, and manage granular ABAC permissions with mandatory SHA-256 audit logging.
          </p>
        </div>

        {/* View Switcher */}
        <div className="flex items-center gap-2 bg-slate-800/80 p-1 rounded-xl border border-slate-700/60 self-start md:self-auto">
          <button
            onClick={() => setActiveTab("matrix")}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition flex items-center gap-1.5 ${
              activeTab === "matrix"
                ? "bg-indigo-600 text-white shadow"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            Institutional Matrix ({allScopes.length})
          </button>
          <button
            onClick={() => setActiveTab("user")}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition flex items-center gap-1.5 ${
              activeTab === "user"
                ? "bg-indigo-600 text-white shadow"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <User className="w-3.5 h-3.5" />
            User Granular Manager
          </button>
        </div>
      </div>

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

      {/* ── 1. INSTITUTIONAL ABAC MATRIX OVERVIEW TABLE ─────────────────────── */}
      {activeTab === "matrix" && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <Layers className="w-4 h-4 text-indigo-400" />
                Active Institutional ABAC Scope Overlays
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Overview of all accounts currently granted Departmental, School, Course, or Subdelegation authorization overlays across TUKE.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => {
                  setActiveTab("user");
                  setShowScopeModal(true);
                }}
                className="px-3.5 py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5 shadow"
              >
                <PlusCircle className="w-3.5 h-3.5" />
                Grant New Scope
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-2.5 px-3 font-semibold">User</th>
                  <th className="py-2.5 px-3 font-semibold">Primary Role</th>
                  <th className="py-2.5 px-3 font-semibold">Scope Type</th>
                  <th className="py-2.5 px-3 font-semibold">Scope Value</th>
                  <th className="py-2.5 px-3 font-semibold">Audit Justification</th>
                  <th className="py-2.5 px-3 font-semibold">Expiration</th>
                  <th className="py-2.5 px-3 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {allScopes.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-3">
                      <div className="font-semibold text-white">
                        {s.user_full_name || "System User"}
                      </div>
                      <div className="text-[11px] font-mono text-indigo-400">
                        {s.user_institutional_id}
                      </div>
                    </td>
                    <td className="py-3 px-3">
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-slate-800 text-slate-300 border border-slate-700">
                        {s.user_role || "STUDENT"}
                      </span>
                    </td>
                    <td className="py-3 px-3 font-semibold text-indigo-400">
                      {s.scope_type}
                    </td>
                    <td className="py-3 px-3 font-mono font-bold text-amber-300">
                      {s.scope_value}
                    </td>
                    <td className="py-3 px-3 text-slate-300 max-w-xs truncate" title={s.reason}>
                      {s.reason || "—"}
                    </td>
                    <td className="py-3 px-3 text-slate-400">
                      {s.expires_at ? new Date(s.expires_at).toLocaleString() : "Permanent"}
                    </td>
                    <td className="py-3 px-3 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          onClick={() => {
                            handleSelectUser(s.user_id);
                            setActiveTab("user");
                          }}
                          className="px-2 py-1 rounded-lg bg-indigo-600/20 hover:bg-indigo-600/40 text-indigo-300 border border-indigo-500/30 text-[11px] font-semibold transition"
                          title="Inspect User"
                        >
                          Manage
                        </button>
                        <button
                          onClick={() => handleRevokeScope(s.user_id, s.id)}
                          className="p-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30 transition"
                          title="Revoke Scope"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ── 2. PER-USER SCOPE & ROLE MANAGER ──────────────────────────────── */}
      <div className={`space-y-6 ${activeTab === "user" ? "block" : "hidden"}`}>
        {/* User Selector Dropdown Bar */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <label className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-2">
            <User className="w-4 h-4 text-indigo-400" />
            Select Institutional User to Manage ({users.length} Total Users Available):
          </label>
          <select
            value={selectedUserId}
            onChange={(e) => handleSelectUser(e.target.value)}
            className="w-full sm:w-96 bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
          >
            {users.map((u) => (
              <option key={u.id} value={u.id}>
                {u.institutional_id} - {u.full_name} ({u.role_name || u.role})
              </option>
            ))}
          </select>
        </div>

        {selectedUser && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Primary Role Assignment Card */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4 h-fit">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center">
                  <KeyRound className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-white uppercase tracking-wider">Primary Role Assignment</h3>
                  <p className="text-xs text-slate-400">{selectedUser.full_name} ({selectedUser.institutional_id})</p>
                </div>
              </div>

              <div className="p-3.5 rounded-xl bg-slate-800/60 border border-slate-700 text-xs space-y-1">
                <div className="flex justify-between">
                  <span className="text-slate-400">Current Role:</span>
                  <span className="font-bold text-indigo-400">{selectedUser.role_name || selectedUser.role}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">MFA Policy:</span>
                  <span className="text-slate-200">
                    {["ACADEMIC_OFFICE", "ID_ADMIN"].includes(newRole) ? "MANDATORY" : "OPTIONAL"}
                  </span>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-300 text-[11px] leading-relaxed">
                <span className="font-bold block uppercase mb-0.5">Security Notice:</span>
                Elevating or changing a user's role immediately terminates all active server-side sessions and purges ephemeral memory.
              </div>

              <form onSubmit={handleUpdateRole} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    New Primary Role *
                  </label>
                  <select
                    value={newRole}
                    onChange={(e) => setNewRole(e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                  >
                    <option value="STUDENT">STUDENT</option>
                    <option value="LECTURER">LECTURER</option>
                    <option value="ACADEMIC_OFFICE">ACADEMIC_OFFICE</option>
                    <option value="ID_ADMIN">ID_ADMIN</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Mandatory Audit Reason *
                  </label>
                  <textarea
                    required
                    rows={3}
                    placeholder="Justification entered into SHA-256 audit ledger..."
                    value={roleReason}
                    onChange={(e) => setRoleReason(e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500"
                  />
                </div>

                <button
                  type="submit"
                  disabled={actionLoading || newRole === (selectedUser.role_name || selectedUser.role)}
                  className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow"
                >
                  <Shield className="w-4 h-4" />
                  Authorize Role Update
                </button>
              </form>
            </div>

            {/* ABAC Scopes Matrix for Selected User */}
            <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                    <Shield className="w-4 h-4 text-indigo-400" />
                    Active Scopes: {selectedUser.full_name} ({selectedUser.institutional_id})
                  </h3>
                  <p className="text-xs text-slate-400 mt-0.5">Granular resource-level authorization overlays.</p>
                </div>

                <button
                  onClick={() => setShowScopeModal(true)}
                  className="px-3.5 py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5 shadow self-start sm:self-auto"
                >
                  <PlusCircle className="w-3.5 h-3.5" />
                  Grant Scope
                </button>
              </div>

              {scopes.length === 0 ? (
                <div className="py-12 text-center text-slate-500 text-xs italic border border-dashed border-slate-800 rounded-xl">
                  No active ABAC scopes or subpermissions granted to this user.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead>
                      <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                        <th className="py-2.5 px-3 font-semibold">Scope Type</th>
                        <th className="py-2.5 px-3 font-semibold">Scope Value</th>
                        <th className="py-2.5 px-3 font-semibold">Audit Justification</th>
                        <th className="py-2.5 px-3 font-semibold">Expiration</th>
                        <th className="py-2.5 px-3 font-semibold text-right">Revoke</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/80">
                      {scopes.map((s) => (
                        <tr key={s.id} className="hover:bg-slate-800/30 transition">
                          <td className="py-3 px-3 font-semibold text-indigo-400">{s.scope_type}</td>
                          <td className="py-3 px-3 font-mono font-bold text-amber-300">
                            {s.scope_value || (s.target_entity_id !== null && s.target_entity_id !== undefined ? `ID: ${s.target_entity_id}` : "ALL")}
                          </td>
                          <td className="py-3 px-3 text-slate-300 max-w-xs truncate" title={s.reason}>
                            {s.reason || "—"}
                          </td>
                          <td className="py-3 px-3 text-slate-400">
                            {s.expires_at ? new Date(s.expires_at).toLocaleString() : "Permanent"}
                          </td>
                          <td className="py-3 px-3 text-right">
                            <button
                              onClick={() => handleRevokeScope(selectedUserId, s.id)}
                              className="p-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30 transition"
                              title="Revoke Scope"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* ── MODAL: GRANT SCOPE ───────────────────────────────────────────── */}
      {showScopeModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setShowScopeModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1">Grant Granular ABAC Scope</h3>
            <p className="text-xs text-slate-400 mb-4">{selectedUser?.full_name} ({selectedUser?.institutional_id})</p>

            <form onSubmit={handleGrantScope} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Scope Type *
                </label>
                <select
                  value={scopeForm.scope_type}
                  onChange={(e) => {
                    const st = e.target.value;
                    let defaultVal = "KPI";
                    if (st === "SCHOOL") defaultVal = "ALL";
                    if (st === "COURSE") defaultVal = "23INF501";
                    if (st === "TEMP_SUBPERMISSION") defaultVal = "LAB_INSPECTION";
                    setScopeForm({ ...scopeForm, scope_type: st, scope_value: defaultVal });
                  }}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                >
                  <option value="DEPARTMENT">DEPARTMENT</option>
                  <option value="SCHOOL">SCHOOL</option>
                  <option value="COURSE">COURSE</option>
                  <option value="TEMP_SUBPERMISSION">TEMP_SUBPERMISSION</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Scope Value / Target Identifier *
                </label>
                <select
                  required
                  value={scopeForm.scope_value}
                  onChange={(e) => setScopeForm({ ...scopeForm, scope_value: e.target.value })}
                  className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
                >
                  {(() => {
                    const st = scopeForm.scope_type;
                    let opts = [];
                    if (st === "DEPARTMENT") {
                      const roomDepts = publicRooms.map((r) => r.department_code).filter(Boolean);
                      opts = Array.from(new Set(["KPI", "KF", "KKUI", "KEM", "KME", "ALL", ...roomDepts])).map((v) => ({ value: v, label: v }));
                    } else if (st === "SCHOOL") {
                      const roomFacs = publicRooms.map((r) => r.faculty_code).filter(Boolean);
                      opts = Array.from(new Set(["ALL", "FEI", "FBERG", "SjF", "StF", "EkF", ...roomFacs])).map((v) => ({ value: v, label: v }));
                    } else if (st === "COURSE") {
                      opts = publicCourses.map((c) => ({ value: c.code, label: `${c.code} — ${c.title}` }));
                      if (!opts.some((o) => o.value === "23INF501")) opts.unshift({ value: "23INF501", label: "23INF501" });
                    } else {
                      opts = [
                        { value: "LAB_INSPECTION", label: "LAB_INSPECTION" },
                        { value: "EXAM_PROCTORING", label: "EXAM_PROCTORING" },
                        { value: "GRADE_SUBMISSION", label: "GRADE_SUBMISSION" },
                        { value: "TIMETABLE_OVERRIDE", label: "TIMETABLE_OVERRIDE" },
                        { value: "ALL", label: "ALL" },
                      ];
                    }
                    if (scopeForm.scope_value && !opts.some((o) => o.value === scopeForm.scope_value)) {
                      opts.unshift({ value: scopeForm.scope_value, label: scopeForm.scope_value });
                    }
                    return opts.map((o) => (
                      <option key={o.value} value={o.value} className="bg-slate-900 text-slate-100">
                        {o.label}
                      </option>
                    ));
                  })()}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Target Entity ID (Optional)
                </label>
                <input
                  type="number"
                  placeholder="e.g. 1"
                  value={scopeForm.target_entity_id}
                  onChange={(e) => setScopeForm({ ...scopeForm, target_entity_id: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Expiry Timestamp (Optional)
                </label>
                <input
                  type="datetime-local"
                  value={scopeForm.expires_at}
                  onChange={(e) => setScopeForm({ ...scopeForm, expires_at: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Audit Justification *
                </label>
                <textarea
                  required
                  rows={3}
                  placeholder="Reason for granting this scope recorded into immutable audit chain..."
                  value={scopeForm.reason}
                  onChange={(e) => setScopeForm({ ...scopeForm, reason: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500"
                />
              </div>

              <button
                type="submit"
                disabled={actionLoading}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
              >
                Grant Authorization Scope
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
