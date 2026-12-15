/**
 * frontend/src/pages/admin/AdminUsers.jsx
 * ID Admin Portal - Tab 1: User Directory & Credential Provisioning
 * Features: User directory with masked PII, new user creation, bulk CSV onboarding,
 * account status toggle with mandatory reason audit trail, and password resets.
 */
import React, { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import {
  Users, UserPlus, Upload, KeyRound, ShieldAlert, CheckCircle2,
  AlertCircle, Search, Filter, X, RefreshCw, Edit3
} from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function AdminUsers() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);

  // Filters
  const [searchQuery, setSearchQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [activeFilter, setActiveFilter] = useState("");

  // Create User Modal
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [createForm, setCreateForm] = useState({
    institutional_id: "",
    full_name: "",
    email: "",
    role_name: "STUDENT",
    password: "",
  });

  // Bulk CSV Onboard Modal
  const [showBulkModal, setShowBulkModal] = useState(false);
  const [csvFile, setCsvFile] = useState(null);
  const [bulkResult, setBulkResult] = useState(null);

  // Status Modal
  const [statusModalUser, setStatusModalUser] = useState(null);
  const [statusReason, setStatusReason] = useState("");

  // Password Reset Modal
  const [resetModalUser, setResetModalUser] = useState(null);
  const [tempPassword, setTempPassword] = useState("");

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setFeedback(null);
    setIsMaintenance(false);
    try {
      const params = new URLSearchParams();
      if (roleFilter) params.append("role", roleFilter);
      if (activeFilter) params.append("is_active", activeFilter);
      params.append("per_page", "250");

      const res = await apiRequest(`/api/iam/users?${params.toString()}`);
      setUsers(res?.items || res?.users || []);
    } catch (err) {
      if (err.status === 503 || err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setFeedback({ type: "error", message: err.message || "Failed to load user directory." });
      }
    } finally {
      setLoading(false);
    }
  }, [roleFilter, activeFilter]);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  // Create Single User
  const handleCreateUser = async (e) => {
    e.preventDefault();
    setActionLoading(true);
    setFeedback(null);

    try {
      const res = await apiRequest("/api/iam/users", {
        method: "POST",
        body: createForm,
      });
      setFeedback({
        type: "success",
        message: `User ${res.user.institutional_id} (${res.user.full_name}) provisioned successfully.`,
      });
      setShowCreateModal(false);
      setCreateForm({
        institutional_id: "",
        full_name: "",
        email: "",
        role_name: "STUDENT",
        password: "",
      });
      await loadUsers();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to create user." });
    } finally {
      setActionLoading(false);
    }
  };

  // Bulk CSV Onboarding
  const handleBulkOnboard = async (e) => {
    e.preventDefault();
    if (!csvFile) return;
    setActionLoading(true);
    setFeedback(null);

    const formData = new FormData();
    formData.append("file", csvFile);

    try {
      const res = await apiRequest("/api/iam/users/bulk-onboard", {
        method: "POST",
        body: formData,
      });
      setBulkResult(res);
      setFeedback({
        type: "success",
        message: `Batch onboard complete: ${res.created_count} users created, ${res.errors?.length || 0} errors.`,
      });
      setCsvFile(null);
      await loadUsers();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Bulk onboarding failed." });
    } finally {
      setActionLoading(false);
    }
  };

  // Toggle User Status (Activate/Suspend)
  const handleStatusToggle = async (e) => {
    e.preventDefault();
    if (!statusModalUser || !statusReason.trim()) return;
    setActionLoading(true);
    setFeedback(null);

    const newStatus = !statusModalUser.is_active;

    try {
      await apiRequest(`/api/iam/users/${statusModalUser.id}/status`, {
        method: "PATCH",
        body: {
          is_active: newStatus,
          reason: statusReason.trim(),
        },
      });
      setFeedback({
        type: "success",
        message: `User ${statusModalUser.institutional_id} is now ${newStatus ? "ACTIVATED" : "SUSPENDED"}.`,
      });
      setStatusModalUser(null);
      setStatusReason("");
      await loadUsers();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to change user status." });
    } finally {
      setActionLoading(false);
    }
  };

  // Reset Password
  const handleResetPassword = async (e) => {
    e.preventDefault();
    if (!resetModalUser || !tempPassword.trim()) return;
    setActionLoading(true);
    setFeedback(null);

    try {
      await apiRequest(`/api/iam/users/${resetModalUser.id}/reset-password`, {
        method: "POST",
        body: {
          new_password: tempPassword.trim(),
        },
      });
      setFeedback({
        type: "success",
        message: `Password reset and active sessions revoked for ${resetModalUser.institutional_id}.`,
      });
      setResetModalUser(null);
      setTempPassword("");
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to reset password." });
    } finally {
      setActionLoading(false);
    }
  };

  const filteredUsers = users.filter((u) => {
    const q = searchQuery.toLowerCase();
    const idMatch = (u.institutional_id || "").toLowerCase().includes(q);
    const nameMatch = (u.full_name || "").toLowerCase().includes(q);
    const emailMatch = (u.email || "").toLowerCase().includes(q);
    return idMatch || nameMatch || emailMatch;
  });

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Institutional User Directory...</p>
      </div>
    );
  }

  if (isMaintenance) {
    return <ModuleUnavailable module="IAM" onRetry={loadUsers} />;
  }

  return (
    <div className="space-y-6">
      {/* ── HEADER & ACTIONS ────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Users className="w-5 h-5 text-indigo-400" />
            Institutional User Directory & Credential Control
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Provision campus accounts, edit profiles, perform bulk student CSV onboardings, and manage security states.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              setShowBulkModal(true);
              setBulkResult(null);
            }}
            className="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-slate-700 rounded-xl text-xs font-semibold transition flex items-center gap-1.5"
          >
            <Upload className="w-3.5 h-3.5" />
            Bulk CSV Onboard
          </button>
          <button
            onClick={() => setShowCreateModal(true)}
            className="px-3.5 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5 shadow"
          >
            <UserPlus className="w-3.5 h-3.5" />
            Create User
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

      {/* ── DIRECTORY TABLE CARD ────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
        {/* Filter Controls */}
        <div className="p-4 border-b border-slate-800 bg-slate-900/50 flex flex-col sm:flex-row gap-3 items-center justify-between">
          <div className="relative w-full sm:w-72">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Search by ID, name, email..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full bg-slate-800 border border-slate-700 rounded-xl pl-9 pr-4 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <div className="flex items-center gap-3 w-full sm:w-auto">
            <div className="flex items-center gap-1.5 text-xs text-slate-400">
              <Filter className="w-3.5 h-3.5" />
              <span>Role:</span>
              <select
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value)}
                className="bg-slate-800 border border-slate-700 rounded-lg px-2.5 py-1 text-xs text-white"
              >
                <option value="">All Roles</option>
                <option value="STUDENT">STUDENT</option>
                <option value="LECTURER">LECTURER</option>
                <option value="ACADEMIC_OFFICE">ACADEMIC_OFFICE</option>
                <option value="ID_ADMIN">ID_ADMIN</option>
              </select>
            </div>

            <div className="flex items-center gap-1.5 text-xs text-slate-400">
              <span>Status:</span>
              <select
                value={activeFilter}
                onChange={(e) => setActiveFilter(e.target.value)}
                className="bg-slate-800 border border-slate-700 rounded-lg px-2.5 py-1 text-xs text-white"
              >
                <option value="">All Statuses</option>
                <option value="true">Active</option>
                <option value="false">Suspended</option>
              </select>
            </div>
          </div>
        </div>

        {/* User Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                <th className="py-3 px-4 font-semibold">Institutional ID</th>
                <th className="py-3 px-4 font-semibold">Full Name</th>
                <th className="py-3 px-4 font-semibold">Email</th>
                <th className="py-3 px-4 font-semibold">Role</th>
                <th className="py-3 px-4 font-semibold text-center">Status</th>
                <th className="py-3 px-4 font-semibold text-center">MFA</th>
                <th className="py-3 px-4 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {filteredUsers.map((u) => (
                <tr key={u.id} className="hover:bg-slate-800/30 transition">
                  <td className="py-3 px-4 font-mono font-bold text-indigo-400">
                    {u.institutional_id}
                  </td>
                  <td className="py-3 px-4 font-medium text-white">
                    {u.full_name}
                  </td>
                  <td className="py-3 px-4 font-mono text-slate-400">
                    {u.email}
                  </td>
                  <td className="py-3 px-4">
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-slate-800 text-slate-300 border border-slate-700">
                      {u.role_name || u.role}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-center">
                    <StatusBadge status={u.is_active ? "ACTIVE" : "SUSPENDED"} />
                  </td>
                  <td className="py-3 px-4 text-center">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                      u.mfa_enabled ? "bg-emerald-500/10 text-emerald-400" : "bg-slate-800 text-slate-500"
                    }`}>
                      {u.mfa_enabled ? "ENABLED" : "OFF"}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-right">
                    <div className="flex items-center justify-end gap-1.5">
                      {/* Admin Edit Record Button */}
                      <Link
                        to={`/admin/profile?userId=${u.id}`}
                        className="px-2.5 py-1 rounded-lg bg-indigo-600/20 hover:bg-indigo-600/40 text-indigo-300 border border-indigo-500/30 text-[11px] font-semibold transition flex items-center gap-1"
                        title="Edit Demographics & Profile Record"
                      >
                        <Edit3 className="w-3 h-3" />
                        <span>Edit Data</span>
                      </Link>

                      <button
                        onClick={() => {
                          setStatusModalUser(u);
                          setStatusReason("");
                        }}
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition ${
                          u.is_active
                            ? "bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border-rose-500/30"
                            : "bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/30"
                        }`}
                      >
                        {u.is_active ? "Suspend" : "Activate"}
                      </button>

                      <button
                        onClick={() => {
                          setResetModalUser(u);
                          setTempPassword("Mais@Temp2026");
                        }}
                        className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-slate-700 text-[11px] font-semibold transition"
                        title="Reset Password"
                      >
                        <KeyRound className="w-3 h-3" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── MODAL: CREATE USER ───────────────────────────────────────────── */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setShowCreateModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-4">Provision Institutional User</h3>

            <form onSubmit={handleCreateUser} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Institutional ID *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. 23INF003 or FAC004"
                  value={createForm.institutional_id}
                  onChange={(e) => setCreateForm({ ...createForm, institutional_id: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white uppercase font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Full Name *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Vikram Sharma"
                  value={createForm.full_name}
                  onChange={(e) => setCreateForm({ ...createForm, full_name: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Email Address *
                </label>
                <input
                  type="email"
                  required
                  placeholder="user@tuke.sk"
                  value={createForm.email}
                  onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Primary Role *
                  </label>
                  <select
                    value={createForm.role_name}
                    onChange={(e) => setCreateForm({ ...createForm, role_name: e.target.value })}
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
                    Initial Password
                  </label>
                  <input
                    type="password"
                    placeholder="Defaults to Mais@2026"
                    value={createForm.password}
                    onChange={(e) => setCreateForm({ ...createForm, password: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                  />
                </div>
              </div>

              <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-300 text-[11px]">
                Accounts with ACADEMIC_OFFICE or ID_ADMIN roles will be enforced with TOTP Multi-Factor Authentication.
              </div>

              <button
                type="submit"
                disabled={actionLoading}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
              >
                Provision Account
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: BULK CSV ONBOARD ───────────────────────────────────────── */}
      {showBulkModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setShowBulkModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-2">Bulk CSV Student Onboarding</h3>
            <p className="text-xs text-slate-400 mb-4">
              Upload a UTF-8 CSV containing required institutional columns:
              <br />
              <code className="text-indigo-300">
                institutional_id, full_name, email, program_code, department_code, batch_year, temp_password
              </code>
            </p>

            <form onSubmit={handleBulkOnboard} className="space-y-4">
              <div className="p-4 border-2 border-dashed border-slate-700 rounded-xl bg-slate-800/40 text-center">
                <input
                  type="file"
                  accept=".csv"
                  required
                  onChange={(e) => setCsvFile(e.target.files[0])}
                  className="w-full text-xs text-slate-400 file:mr-4 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-semibold file:bg-indigo-600 file:text-white hover:file:bg-indigo-500"
                />
              </div>

              {bulkResult && (
                <div className="p-3 bg-slate-800 rounded-xl text-xs space-y-1">
                  <div className="text-emerald-400 font-bold">
                    Successfully Provisioned: {bulkResult.created_count}
                  </div>
                  {bulkResult.errors && bulkResult.errors.length > 0 && (
                    <div className="text-rose-400">
                      Failed rows: {bulkResult.errors.length}
                    </div>
                  )}
                </div>
              )}

              <button
                type="submit"
                disabled={actionLoading || !csvFile}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
              >
                Execute Bulk Provisioning
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: STATUS CHANGE (SUSPEND / ACTIVATE) ────────────────────── */}
      {statusModalUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setStatusModalUser(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1">
              {statusModalUser.is_active ? "Suspend Account" : "Activate Account"}
            </h3>
            <p className="text-xs text-slate-400 mb-4">
              Target: {statusModalUser.full_name} ({statusModalUser.institutional_id})
            </p>

            <form onSubmit={handleStatusToggle} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Mandatory Audit Reason *
                </label>
                <textarea
                  required
                  rows={3}
                  placeholder="State the administrative reason recorded into immutable audit logs..."
                  value={statusReason}
                  onChange={(e) => setStatusReason(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => setStatusModalUser(null)}
                  className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className={`flex-1 py-2.5 text-white rounded-xl text-xs font-bold transition shadow ${
                    statusModalUser.is_active
                      ? "bg-rose-600 hover:bg-rose-500 shadow-rose-600/30"
                      : "bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/30"
                  }`}
                >
                  Confirm {statusModalUser.is_active ? "Suspension" : "Activation"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: PASSWORD RESET ────────────────────────────────────────── */}
      {resetModalUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setResetModalUser(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1">
              Reset Password &bull; {resetModalUser.institutional_id}
            </h3>
            <p className="text-xs text-slate-400 mb-4">
              Warning: Resetting password terminates all active server-side sessions for this account.
            </p>

            <form onSubmit={handleResetPassword} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  New Temporary Password *
                </label>
                <input
                  type="text"
                  required
                  value={tempPassword}
                  onChange={(e) => setTempPassword(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                />
              </div>

              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => setResetModalUser(null)}
                  className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="flex-1 py-2.5 bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs font-bold transition shadow-lg shadow-rose-600/30"
                >
                  Reset & Revoke Sessions
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
