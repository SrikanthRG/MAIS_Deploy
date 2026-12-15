/**
 * frontend/src/pages/student/StudentExams.jsx
 * Student Portal - Tab 3: Exams & Results
 * Features: Live Hall Ticket eligibility gate, Hall Ticket PDF download,
 * upcoming examination timetable, CIA internal marks roster, published semester SGPA/CGPA history,
 * and Unofficial Transcript PDF download.
 */
import React, { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import {
  Award, FileText, CheckCircle2, XCircle, AlertTriangle,
  Calendar, Clock, Download, ArrowRight, BookOpen, RefreshCw
} from "lucide-react";
import { apiRequest, downloadPdf } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function StudentExams() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);

  // PDF download loading states
  const [downloadingHallTicket, setDownloadingHallTicket] = useState(false);
  const [downloadingTranscript, setDownloadingTranscript] = useState(false);
  const [actionError, setActionError] = useState(null);

  const loadExamsOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    setIsMaintenance(false);
    try {
      const res = await apiRequest("/api/exams/student/overview");
      setData(res);
    } catch (err) {
      if (err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setError(err.message || "Failed to load examination records.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadExamsOverview();
  }, [loadExamsOverview]);

  const handleDownloadHallTicket = async () => {
    setDownloadingHallTicket(true);
    setActionError(null);
    try {
      await downloadPdf("/api/exams/student/hall-ticket", `${data?.roll_number || "Student"}_HallTicket.pdf`);
    } catch (err) {
      setActionError(err.message || "Unable to download Hall Ticket.");
    } finally {
      setDownloadingHallTicket(false);
    }
  };

  const handleDownloadTranscript = async () => {
    setDownloadingTranscript(true);
    setActionError(null);
    try {
      await downloadPdf("/api/exams/student/unofficial-transcript", `${data?.roll_number || "Student"}_UnofficialTranscript.pdf`);
    } catch (err) {
      setActionError(err.message || "Unable to download Unofficial Transcript.");
    } finally {
      setDownloadingTranscript(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Examination & Results System...</p>
      </div>
    );
  }

  if (isMaintenance) {
    return <ModuleUnavailable module="Examinations" onRetry={loadExamsOverview} />;
  }

  if (error) {
    return (
      <div className="p-6 bg-rose-500/10 border border-rose-500/20 rounded-2xl text-rose-300 text-sm max-w-xl mx-auto my-8 text-center">
        <AlertTriangle className="w-8 h-8 text-rose-400 mx-auto mb-2" />
        <p className="font-semibold">{error}</p>
        <button
          onClick={loadExamsOverview}
          className="mt-4 px-4 py-2 bg-rose-600 hover:bg-rose-500 text-white rounded-lg text-xs font-semibold transition"
        >
          Try Again
        </button>
      </div>
    );
  }

  const {
    roll_number,
    cgpa,
    hall_ticket_eligibility,
    exam_schedules = [],
    internal_marks = [],
    published_results = [],
  } = data || {};

  const isEligible = hall_ticket_eligibility?.eligible;
  const blockingReasons = hall_ticket_eligibility?.blocking_reasons || [];

  return (
    <div className="space-y-6">
      {/* ── TOP METRICS & ACTIONS ────────────────────────────────────────── */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* CGPA Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl flex items-center justify-between">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Cumulative GPA</span>
            <div className="text-3xl font-black text-indigo-400 mt-1">
              {cgpa ? parseFloat(cgpa).toFixed(2) : "—"}
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5">Scale 10.0 &bull; Autonomous Scheme</p>
          </div>
          <div className="w-12 h-12 rounded-xl bg-indigo-600/10 border border-indigo-500/20 text-indigo-400 flex items-center justify-center">
            <Award className="w-6 h-6" />
          </div>
        </div>

        {/* Hall Ticket Status Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl flex items-center justify-between">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Hall Ticket Gate</span>
            <div className="mt-1 flex items-center gap-2">
              {isEligible ? (
                <span className="inline-flex items-center gap-1.5 text-emerald-400 font-bold text-lg">
                  <CheckCircle2 className="w-5 h-5" /> Issued / Cleared
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-rose-400 font-bold text-lg">
                  <XCircle className="w-5 h-5" /> Blocked
                </span>
              )}
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {isEligible ? "No disciplinary or fee holds" : `${blockingReasons.length} Active Hold(s)`}
            </p>
          </div>
          <div className={`w-12 h-12 rounded-xl flex items-center justify-center border ${
            isEligible ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-400" : "bg-rose-500/10 border-rose-500/20 text-rose-400"
          }`}>
            <FileText className="w-6 h-6" />
          </div>
        </div>

        {/* Unofficial Transcript Action */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl flex flex-col justify-between">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Student Record</span>
            <h4 className="text-sm font-bold text-white mt-1">Unofficial Transcript</h4>
            <p className="text-[11px] text-slate-400">Watermarked progress report with SGPA history</p>
          </div>
          <button
            onClick={handleDownloadTranscript}
            disabled={downloadingTranscript}
            className="mt-3 w-full py-2 bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-indigo-300 hover:text-white border border-slate-700 rounded-xl text-xs font-semibold transition flex items-center justify-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5" />
            {downloadingTranscript ? "Generating PDF..." : "Download Transcript (PDF)"}
          </button>
        </div>
      </div>

      {actionError && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center justify-between">
          <span>{actionError}</span>
          <button onClick={() => setActionError(null)} className="text-slate-400 hover:text-white">&times;</button>
        </div>
      )}

      {/* ── 1. HALL TICKET ELIGIBILITY GATE CARD ──────────────────────────── */}
      <div className={`rounded-2xl p-6 shadow-xl border-2 transition ${
        isEligible
          ? "bg-emerald-500/5 border-emerald-500/30"
          : "bg-rose-500/10 border-rose-500/40"
      }`}>
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider ${
                isEligible ? "bg-emerald-500/20 text-emerald-300" : "bg-rose-500/20 text-rose-300"
              }`}>
                {isEligible ? "CLEARANCE PASSED" : "EXAM CLEARANCE FAILED"}
              </span>
              <h3 className="text-base font-bold text-white">
                Semester Examination Hall Ticket & Admittance Card
              </h3>
            </div>

            {isEligible ? (
              <p className="text-xs text-emerald-200/90 leading-relaxed max-w-2xl">
                Congratulations! You have satisfied both the <strong>75.0% minimum attendance requirement</strong> and the <strong>zero outstanding fee balance gate</strong>. Your verified Hall Ticket is available for download below. Please print and bring this document along with your Institutional ID Card to every exam session.
              </p>
            ) : (
              <div className="space-y-2">
                <p className="text-xs text-rose-200/90 leading-relaxed">
                  Your Hall Ticket has been <strong>temporarily blocked</strong> by the Controller of Examinations due to the following clearance deficit(s):
                </p>
                <ul className="space-y-1.5 mt-2">
                  {blockingReasons.map((reason, idx) => (
                    <li key={idx} className="flex items-start gap-2 text-xs font-semibold text-rose-300">
                      <span className="w-1.5 h-1.5 rounded-full bg-rose-400 mt-1.5 shrink-0" />
                      <span>{reason}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="shrink-0 flex flex-col sm:flex-row gap-3">
            {isEligible ? (
              <button
                onClick={handleDownloadHallTicket}
                disabled={downloadingHallTicket}
                className="px-5 py-3 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow-lg shadow-emerald-600/20"
              >
                <Download className="w-4 h-4" />
                {downloadingHallTicket ? "Preparing Hall Ticket..." : "Download Official Hall Ticket (PDF)"}
              </button>
            ) : (
              <Link
                to="/student/fees"
                className="px-5 py-3 bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow-lg shadow-rose-600/20"
              >
                <span>Resolve Fee Balance</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
            )}
          </div>
        </div>
      </div>

      {/* ── 2. UPCOMING EXAMINATION TIMETABLE ────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2">
          <Calendar className="w-4 h-4 text-indigo-400" />
          Scheduled End-Semester Examinations
        </h2>

        {exam_schedules.length === 0 ? (
          <p className="text-xs text-slate-500 italic py-4">No end-semester examination timetables published yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Date</th>
                  <th className="py-3 px-4 font-semibold">Session / Time</th>
                  <th className="py-3 px-4 font-semibold">Course Code</th>
                  <th className="py-3 px-4 font-semibold">Subject Title</th>
                  <th className="py-3 px-4 font-semibold">Examination Hall</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {exam_schedules.map((s, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-4 font-medium text-slate-200">
                      {new Date(s.exam_date).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" })}
                    </td>
                    <td className="py-3 px-4 text-slate-300 font-mono">
                      {s.start_time} &ndash; {s.end_time}
                    </td>
                    <td className="py-3 px-4 font-mono font-bold text-indigo-400">
                      {s.course_code}
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-100">
                      {s.course_title}
                    </td>
                    <td className="py-3 px-4 text-slate-300">
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-200 border border-slate-700">
                        {s.venue || "Main Exam Hall"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── 3. CONTINUOUS INTERNAL ASSESSMENT (CIA) MARKS ────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2">
          <BookOpen className="w-4 h-4 text-indigo-400" />
          Continuous Internal Assessment (CIA) & Practical Marks
        </h2>

        {internal_marks.length === 0 ? (
          <p className="text-xs text-slate-500 italic py-4">Internal marks are currently under draft entry by department faculty.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {internal_marks.map((m, idx) => (
              <div key={idx} className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 flex flex-col justify-between">
                <div>
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div>
                      <span className="font-mono text-[10px] font-bold text-indigo-400 uppercase">{m.course_code}</span>
                      <h4 className="text-xs font-semibold text-white line-clamp-1">{m.course_title}</h4>
                    </div>
                    <StatusBadge status={m.state} />
                  </div>

                  <p className="text-xs text-slate-300 font-medium mt-1">{m.component_title}</p>
                </div>

                <div className="pt-3 mt-3 border-t border-slate-800 flex items-center justify-between">
                  <span className="text-[11px] text-slate-400">Weight: {m.weight_percent}%</span>
                  <div className="text-right">
                    <span className="text-base font-extrabold text-white">{m.score}</span>
                    <span className="text-xs text-slate-400">/{m.max_score}</span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ── 4. PUBLISHED RESULTS & GRADE HISTORY ──────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2">
          <Award className="w-4 h-4 text-indigo-400" />
          Official Published Semester Results
        </h2>

        {published_results.length === 0 ? (
          <p className="text-xs text-slate-500 italic py-4">No semester results have been officially published yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Semester</th>
                  <th className="py-3 px-4 font-semibold text-center">SGPA</th>
                  <th className="py-3 px-4 font-semibold text-center">CGPA</th>
                  <th className="py-3 px-4 font-semibold text-center">Credits Earned</th>
                  <th className="py-3 px-4 font-semibold">Result Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Published Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {published_results.map((r, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/30 transition">
                    <td className="py-3.5 px-4 font-semibold text-white">
                      {r.semester_code}
                    </td>
                    <td className="py-3.5 px-4 text-center font-bold text-indigo-400 font-mono">
                      {r.sgpa ? parseFloat(r.sgpa).toFixed(2) : "—"}
                    </td>
                    <td className="py-3.5 px-4 text-center font-bold text-emerald-400 font-mono">
                      {r.cgpa ? parseFloat(r.cgpa).toFixed(2) : "—"}
                    </td>
                    <td className="py-3.5 px-4 text-center text-slate-300 font-mono">
                      {r.credits_earned || 0}
                    </td>
                    <td className="py-3.5 px-4">
                      <StatusBadge status={r.result_status || "PASS"} />
                    </td>
                    <td className="py-3.5 px-4 text-right text-slate-400">
                      {r.published_at ? new Date(r.published_at).toLocaleDateString() : "Official"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
