/**
 * frontend/src/pages/admin/AdminHealth.jsx
 * ID Admin Portal - Tab 4: System Health, Module Maintenance & Security Settings
 * Features: Live module status toggles (fault-isolation control), SQLite WAL database
 * telemetry & backups, and encrypted integration setting management.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  Activity, Database, Shield, ToggleLeft, ToggleRight,
  Download, PlusCircle, Edit3, CheckCircle2, AlertTriangle,
  Cpu, HardDrive, Key, X, RefreshCw, Bot, Zap
} from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function AdminHealth() {
  const [healthData, setHealthData] = useState(null);
  const [settings, setSettings] = useState([]);
  const [aiMode, setAiMode] = useState("FULL");
  const [aiModeLoading, setAiModeLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);

  // Edit Setting Modal
  const [editSettingKey, setEditSettingKey] = useState(null);
  const [settingValue, setSettingValue] = useState("");
  const [settingIsSecret, setSettingIsSecret] = useState(true);

  const loadHealthAndSettings = useCallback(async () => {
    setLoading(true);
    setFeedback(null);
    try {
      const [hRes, sRes, mRes] = await Promise.all([
        apiRequest("/api/iam/system/health"),
        apiRequest("/api/iam/system/settings"),
        apiRequest("/api/iam/system/ai-mode"),
      ]);
      setHealthData(hRes);
      setSettings(sRes?.settings || []);
      setAiMode((mRes?.mode || hRes?.ai_bot_mode || "FULL").toUpperCase());
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to load system telemetry." });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHealthAndSettings();
  }, [loadHealthAndSettings]);

  // Switch AI Assistant Working Mode (FULL vs LIGHTWEIGHT)
  const handleAiModeChange = async (nextMode) => {
    if (aiModeLoading || aiMode === nextMode) return;
    setAiModeLoading(true);
    setFeedback(null);
    try {
      const res = await apiRequest("/api/iam/system/ai-mode", {
        method: "PUT",
        body: { mode: nextMode },
      });
      const updated = (res?.mode || nextMode).toUpperCase();
      setAiMode(updated);
      setFeedback({
        type: "success",
        message:
          updated === "LIGHTWEIGHT"
            ? "AI working mode switched to Lightweight Navigation Mode (instant rule-based deep links, zero LLM inference)."
            : "AI working mode switched to Full Response Mode (local Ollama llama3.2:1b + live scoped data tools).",
      });
      const sRes = await apiRequest("/api/iam/system/settings");
      setSettings(sRes?.settings || []);
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to update AI working mode." });
    } finally {
      setAiModeLoading(false);
    }
  };

  // Toggle Module Maintenance Mode
  const handleToggleMaintenance = async (moduleName, currentStatus) => {
    if (moduleName.toLowerCase() === "iam") {
      alert("IAM Security Core cannot be placed in maintenance mode.");
      return;
    }

    const willEnable = currentStatus !== "MAINTENANCE";
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/iam/system/modules/${moduleName}/maintenance`, {
        method: "POST",
        body: { enabled: willEnable },
      });
      setFeedback({
        type: "success",
        message: `Module "${moduleName}" transitioned to ${willEnable ? "MAINTENANCE (HTTP 503)" : "ONLINE"}.`,
      });
      await loadHealthAndSettings();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to toggle module maintenance." });
    } finally {
      setActionLoading(false);
    }
  };

  // Run Database Backup
  const handleCreateBackup = async () => {
    setActionLoading(true);
    setFeedback(null);
    try {
      const res = await apiRequest("/api/iam/system/backup", { method: "POST" });
      setFeedback({
        type: "success",
        message: `Live SQLite WAL backup created: ${res.backup_file || "backup.sqlite"} (${res.size_bytes || 0} bytes).`,
      });
      await loadHealthAndSettings();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Database backup failed." });
    } finally {
      setActionLoading(false);
    }
  };

  // Update System Setting
  const handleSaveSetting = async (e) => {
    e.preventDefault();
    if (!editSettingKey) return;
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/iam/system/settings/${encodeURIComponent(editSettingKey)}`, {
        method: "PUT",
        body: {
          value: settingValue,
          is_secret: settingIsSecret,
        },
      });
      setFeedback({ type: "success", message: `Integration key "${editSettingKey}" securely updated.` });
      setEditSettingKey(null);
      setSettingValue("");
      await loadHealthAndSettings();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to update integration setting." });
    } finally {
      setActionLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading System Telemetry & Module Health...</p>
      </div>
    );
  }

  const { modules = {}, database = {}, backups = [] } = healthData || {};

  return (
    <div className="space-y-6">
      {/* ── HEADER ──────────────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Activity className="w-5 h-5 text-indigo-400" />
            System Telemetry, Fault-Isolation & Maintenance
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Monitor decoupled module states, take live SQLite WAL snapshots, and manage integration keys.
          </p>
        </div>

        <button
          onClick={loadHealthAndSettings}
          className="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-slate-700 rounded-xl text-xs font-semibold transition flex items-center gap-1.5 self-start sm:self-auto"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh Metrics
        </button>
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

      {/* ── 0. AI ASSISTANT WORKING MODE CONTROL ─────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <Bot className="w-4 h-4 text-indigo-400" />
              AI Assistant Working Mode
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Persisted in SQLite across all Gunicorn workers; updates take effect immediately with zero restart.
            </p>
          </div>
          <span
            className={`px-3 py-1 rounded-full text-xs font-bold border self-start sm:self-auto ${
              aiMode === "LIGHTWEIGHT"
                ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                : "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
            }`}
          >
            {aiMode === "LIGHTWEIGHT" ? "Lightweight Navigation Mode" : "Full Response Mode"}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <button
            type="button"
            disabled={aiModeLoading}
            onClick={() => handleAiModeChange("FULL")}
            className={`text-left p-4 rounded-xl border transition flex items-start gap-3 ${
              aiMode === "FULL"
                ? "bg-indigo-600/15 border-indigo-500 ring-1 ring-indigo-500/40"
                : "bg-slate-800/40 border-slate-800 hover:border-slate-700"
            }`}
          >
            <div className={`p-2 rounded-lg shrink-0 ${aiMode === "FULL" ? "bg-indigo-600 text-white" : "bg-slate-800 text-slate-400"}`}>
              <Cpu className="w-4 h-4" />
            </div>
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-white">Full Response Mode</span>
                {aiMode === "FULL" && (
                  <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300">
                    Active
                  </span>
                )}
              </div>
              <p className="text-[11px] text-slate-400 leading-relaxed">
                Uses local Ollama LLM (<code>llama3.2:1b</code>) for natural-language answers, live scoped data queries, and verified deep links.
              </p>
            </div>
          </button>

          <button
            type="button"
            disabled={aiModeLoading}
            onClick={() => handleAiModeChange("LIGHTWEIGHT")}
            className={`text-left p-4 rounded-xl border transition flex items-start gap-3 ${
              aiMode === "LIGHTWEIGHT"
                ? "bg-amber-500/15 border-amber-500 ring-1 ring-amber-500/40"
                : "bg-slate-800/40 border-slate-800 hover:border-slate-700"
            }`}
          >
            <div className={`p-2 rounded-lg shrink-0 ${aiMode === "LIGHTWEIGHT" ? "bg-amber-500 text-slate-950" : "bg-slate-800 text-slate-400"}`}>
              <Zap className="w-4 h-4" />
            </div>
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-white">Lightweight Navigation Mode</span>
                {aiMode === "LIGHTWEIGHT" && (
                  <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300">
                    Active
                  </span>
                )}
              </div>
              <p className="text-[11px] text-slate-400 leading-relaxed">
                Bypasses LLM for instant, deterministic role-scoped deep-link navigation with zero inference latency.
              </p>
            </div>
          </button>
        </div>
      </div>

      {/* ── 1. MODULE FAULT-ISOLATION & MAINTENANCE TOGGLES ──────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div>
          <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Shield className="w-4 h-4 text-indigo-400" />
            Decoupled Modular Architecture & Maintenance Controls
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Taking a module offline returns <code>503 Service Unavailable</code> to that module without affecting other services.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {Object.entries(modules).map(([name, status]) => {
            const isIam = name.toLowerCase() === "iam";
            const isMaint = status === "MAINTENANCE";

            return (
              <div
                key={name}
                className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 flex items-center justify-between"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-xs text-white uppercase tracking-wider">{name}</span>
                    <StatusBadge status={status} />
                  </div>
                  <span className="text-[10px] text-slate-400 block mt-1">
                    {isIam ? "Immutable Zero-Trust Core" : isMaint ? "Module returns HTTP 503" : "Active & Healthy"}
                  </span>
                </div>

                {!isIam ? (
                  <button
                    onClick={() => handleToggleMaintenance(name, status)}
                    disabled={actionLoading}
                    className={`p-1.5 rounded-lg border transition ${
                      isMaint
                        ? "bg-amber-500/20 text-amber-300 border-amber-500/40 hover:bg-amber-500/30"
                        : "bg-emerald-500/10 text-emerald-400 border-emerald-500/30 hover:bg-emerald-500/20"
                    }`}
                    title={isMaint ? "Restore to Online" : "Place in Maintenance"}
                  >
                    {isMaint ? <ToggleRight className="w-5 h-5" /> : <ToggleLeft className="w-5 h-5" />}
                  </button>
                ) : (
                  <span className="text-[10px] text-slate-500 font-mono">LOCKED_ON</span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* ── 2. DATABASE TELEMETRY & WAL BACKUPS ───────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Telemetry Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4 h-fit">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center">
              <Database className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white uppercase tracking-wider">Database Telemetry</h3>
              <p className="text-xs text-slate-400">SQLite 3.40+ WAL Persistence</p>
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-800/60 border border-slate-700 text-xs space-y-2">
            <div className="flex justify-between">
              <span className="text-slate-400">Journal Mode:</span>
              <span className="font-mono font-bold text-emerald-400 uppercase">{database.journal_mode || "WAL"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Database Size:</span>
              <span className="font-mono text-slate-200">
                {((database.size_bytes || 0) / 1024).toFixed(1)} KB
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Database Path:</span>
              <span className="font-mono text-[10px] text-slate-400 truncate max-w-[140px]">{database.path}</span>
            </div>
          </div>

          <button
            onClick={handleCreateBackup}
            disabled={actionLoading}
            className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow"
          >
            <Download className="w-4 h-4" />
            {actionLoading ? "Executing Snapshot..." : "Create Live WAL Backup Now"}
          </button>
        </div>

        {/* Backups List */}
        <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <HardDrive className="w-4 h-4 text-indigo-400" />
            Live SQLite WAL Database Snapshots
          </h3>

          {backups.length === 0 ? (
            <p className="text-xs text-slate-500 italic py-8 text-center">No database backups generated yet.</p>
          ) : (
            <div className="space-y-2">
              {backups.map((b, idx) => (
                <div
                  key={idx}
                  className="p-3 rounded-xl bg-slate-800/40 border border-slate-800 flex items-center justify-between text-xs"
                >
                  <div className="flex items-center gap-2.5">
                    <Database className="w-4 h-4 text-indigo-400" />
                    <div>
                      <span className="font-mono font-bold text-slate-200 block">{b.filename}</span>
                      <span className="text-[10px] text-slate-500 font-mono">
                        {new Date(b.created_at).toLocaleString()}
                      </span>
                    </div>
                  </div>
                  <span className="font-mono text-slate-300 font-bold">
                    {(b.size_bytes / 1024).toFixed(1)} KB
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* ── 3. EXTERNAL INTEGRATION KEYS ─────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div>
          <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Key className="w-4 h-4 text-indigo-400" />
            Encrypted System Integration Keys & Settings
          </h3>
          <p className="text-xs text-slate-400 mt-0.5">Secrets are encrypted at rest with Fernet and masked in UI displays.</p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                <th className="py-2.5 px-3 font-semibold">Setting Key</th>
                <th className="py-2.5 px-3 font-semibold">Value</th>
                <th className="py-2.5 px-3 font-semibold text-center">Secret</th>
                <th className="py-2.5 px-3 font-semibold text-right">Update</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {settings.map((s) => (
                <tr key={s.key} className="hover:bg-slate-800/30 transition">
                  <td className="py-3 px-3 font-mono font-bold text-indigo-400">{s.key}</td>
                  <td className="py-3 px-3 font-mono text-slate-300">
                    {s.is_secret ? "••••••••••••••••" : s.value}
                  </td>
                  <td className="py-3 px-3 text-center">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                      s.is_secret ? "bg-amber-500/10 text-amber-400" : "bg-slate-800 text-slate-400"
                    }`}>
                      {s.is_secret ? "ENCRYPTED" : "PLAIN"}
                    </span>
                  </td>
                  <td className="py-3 px-3 text-right">
                    <button
                      onClick={() => {
                        setEditSettingKey(s.key);
                        setSettingValue("");
                        setSettingIsSecret(s.is_secret);
                      }}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-slate-700 text-[11px] font-semibold transition"
                    >
                      <Edit3 className="w-3 h-3" />
                      Edit
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── MODAL: UPDATE SETTING ────────────────────────────────────────── */}
      {editSettingKey && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setEditSettingKey(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1">Update System Setting</h3>
            <p className="text-xs text-slate-400 mb-4 font-mono">{editSettingKey}</p>

            <form onSubmit={handleSaveSetting} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  New Value *
                </label>
                <input
                  type={settingIsSecret ? "password" : "text"}
                  required
                  placeholder="Enter updated key or endpoint value..."
                  value={settingValue}
                  onChange={(e) => setSettingValue(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                />
              </div>

              <div className="flex items-center gap-2">
                <input
                  type="checkbox"
                  id="is_secret"
                  checked={settingIsSecret}
                  onChange={(e) => setSettingIsSecret(e.target.checked)}
                  className="rounded border-slate-700 bg-slate-800 text-indigo-600 focus:ring-indigo-500"
                />
                <label htmlFor="is_secret" className="text-xs text-slate-300">
                  Encrypt at Rest with Fernet (Secret)
                </label>
              </div>

              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => setEditSettingKey(null)}
                  className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="flex-1 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold transition"
                >
                  Save Integration Key
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
