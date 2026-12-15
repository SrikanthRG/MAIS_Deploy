/**
 * frontend/src/pages/academic_office/AcademicOfficeStub.jsx
 * Placeholder Stub for Academic Office Portal (Scheduled for Step 9).
 */
import React from "react";
import { GraduationCap, Calendar, FileCheck, ShieldCheck } from "lucide-react";

export default function AcademicOfficeStub({ title = "Academic Office Administration" }) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 shadow-xl max-w-3xl mx-auto my-8 text-center">
      <div className="w-16 h-16 rounded-2xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center mx-auto mb-4">
        <GraduationCap className="w-8 h-8" />
      </div>
      <h2 className="text-xl font-bold text-white mb-2">{title}</h2>
      <span className="inline-block px-3 py-1 rounded-full text-xs font-semibold bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 mb-4">
        Scheduled for Delivery in Step 9
      </span>
      <p className="text-sm text-slate-300 max-w-lg mx-auto mb-8 leading-relaxed">
        The Autonomous College Academic Office & Examination Control Suite will be fully unlocked in Step 9.
        It features program curriculum setup, master timetable slot allocation, hall ticket batch generation,
        official result moderation, external degree verification approval, and government regulatory CSV exports.
      </p>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-left">
        <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800">
          <Calendar className="w-5 h-5 text-indigo-400 mb-2" />
          <h4 className="text-xs font-bold text-white">Timetables & Slots</h4>
          <p className="text-[11px] text-slate-400 mt-1">Conflict-free room, faculty, and section master matrix.</p>
        </div>
        <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800">
          <FileCheck className="w-5 h-5 text-indigo-400 mb-2" />
          <h4 className="text-xs font-bold text-white">Exam Control</h4>
          <p className="text-[11px] text-slate-400 mt-1">Hall ticket gating, mark unlock overrides, and SGPA publication.</p>
        </div>
        <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800">
          <ShieldCheck className="w-5 h-5 text-indigo-400 mb-2" />
          <h4 className="text-xs font-bold text-white">Direct Verification</h4>
          <p className="text-[11px] text-slate-400 mt-1">External background verification request processing.</p>
        </div>
      </div>
    </div>
  );
}
