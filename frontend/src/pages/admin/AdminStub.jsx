/**
 * frontend/src/pages/admin/AdminStub.jsx
 * Placeholder Stub for ID Admin Portal (Scheduled for Step 9).
 */
import React from "react";
import { Shield, Users, List, Activity } from "lucide-react";

export default function AdminStub({ title = "Institutional Identity & Security Administration" }) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 shadow-xl max-w-3xl mx-auto my-8 text-center">
      <div className="w-16 h-16 rounded-2xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center mx-auto mb-4">
        <Shield className="w-8 h-8" />
      </div>
      <h2 className="text-xl font-bold text-white mb-2">{title}</h2>
      <span className="inline-block px-3 py-1 rounded-full text-xs font-semibold bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 mb-4">
        Scheduled for Delivery in Step 9
      </span>
      <p className="text-sm text-slate-300 max-w-lg mx-auto mb-8 leading-relaxed">
        The ID Admin Security Management Portal will be fully unlocked in Step 9.
        It features user provisioning, password resets, role & scope assignment, server-side session termination,
        tamper-evident SHA-256 hash-chained audit log inspection, and system health telemetry.
      </p>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-left">
        <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800">
          <Users className="w-5 h-5 text-indigo-400 mb-2" />
          <h4 className="text-xs font-bold text-white">User Directory</h4>
          <p className="text-[11px] text-slate-400 mt-1">Manage institutional credentials, profiles, and MFA states.</p>
        </div>
        <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800">
          <List className="w-5 h-5 text-indigo-400 mb-2" />
          <h4 className="text-xs font-bold text-white">Immutable Audit Chain</h4>
          <p className="text-[11px] text-slate-400 mt-1">Verify SHA-256 hash integrity across all mutation records.</p>
        </div>
        <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800">
          <Activity className="w-5 h-5 text-indigo-400 mb-2" />
          <h4 className="text-xs font-bold text-white">System Telemetry</h4>
          <p className="text-[11px] text-slate-400 mt-1">Fault-isolated module status, WAL checkpoints, and Ollama metrics.</p>
        </div>
      </div>
    </div>
  );
}
