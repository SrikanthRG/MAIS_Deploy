/**
 * frontend/src/components/ModuleUnavailable.jsx
 * Graceful 503 Maintenance / Fault Isolation fallback card.
 */
import React from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";

export default function ModuleUnavailable({ module = "This Service", onRetry }) {
  return (
    <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-8 text-center my-6 shadow-lg max-w-2xl mx-auto">
      <div className="w-14 h-14 rounded-full bg-amber-500/20 text-amber-400 flex items-center justify-center mx-auto mb-4">
        <AlertTriangle className="w-8 h-8" />
      </div>
      <h3 className="text-xl font-bold text-amber-300 mb-2">
        {module} Under Scheduled Maintenance
      </h3>
      <p className="text-sm text-slate-300 max-w-md mx-auto mb-6">
        The Autonomous College administrative team has temporarily taken the <strong>{module}</strong> module offline for system synchronization or batch processing.
        All other academic portals remain fully operational.
      </p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="inline-flex items-center gap-2 px-4 py-2 bg-amber-600 hover:bg-amber-500 text-white rounded-lg text-sm font-medium transition shadow"
        >
          <RefreshCw className="w-4 h-4" />
          Check Service Status
        </button>
      )}
    </div>
  );
}
