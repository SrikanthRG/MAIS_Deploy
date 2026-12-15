/**
 * frontend/src/pages/lecturer/LecturerAdvising.jsx
 * Lecturer Portal - Tab 4: Advising & Mentorship
 * Features: Mentee standing directory with <75% attendance badges & CGPA,
 * and Student Leave/Certificate Request Approval Queue.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  UserCheck, Users, AlertTriangle, CheckCircle2, XCircle,
  Clock, Award, MessageSquare, X, RefreshCw
} from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function LecturerAdvising() {
  const [mentees, setMentees] = useState([]);
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);

  // Review Modal State
  const [reviewModalItem, setReviewModalItem] = useState(null);
  const [reviewStatus, setReviewStatus] = useState("APPROVED");
  const [reviewerNotes, setReviewerNotes] = useState("");
  const [reviewLoading, setReviewLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const loadAdvisingData = useCallback(async () => {
    setLoading(true);
    setError(null);
    setIsMaintenance(false);
    try {
      const [menteesRes, requestsRes] = await Promise.all([
        apiRequest("/api/academics/lecturer/mentees"),
        apiRequest("/api/academics/lecturer/advisor-requests"),
      ]);
      setMentees(menteesRes?.mentees || []);
      setRequests(requestsRes?.requests || []);
    } catch (err) {
      if (err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setError(err.message || "Failed to load mentee records.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAdvisingData();
  }, [loadAdvisingData]);

  const openReviewModal = (req, status) => {
    setReviewModalItem(req);
    setReviewStatus(status);
    setReviewerNotes("");
    setFeedback(null);
  };

  const handleReviewSubmit = async (e) => {
    e.preventDefault();
    if (!reviewModalItem) return;

    setReviewLoading(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/academics/lecturer/advisor-requests/${reviewModalItem.id}/review`, {
        method: "POST",
        body: {
          status: reviewStatus,
          reviewer_notes: reviewerNotes.trim() || undefined,
        },
      });
      setFeedback({
        type: "success",
        message: `Request REQ-${reviewModalItem.id} successfully marked as ${reviewStatus}.`,
      });
      setReviewModalItem(null);
      await loadAdvisingData();
    } catch (err) {
      setFeedback({
        type: "error",
        message: err.message || "Failed to submit request review.",
      });
    } finally {
      setReviewLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Mentee & Advising Dashboard...</p>
      </div>
    );
  }

  if (isMaintenance) {
    return <ModuleUnavailable module="Academics" onRetry={loadAdvisingData} />;
  }

  if (error) {
    return (
      <div className="p-6 bg-rose-500/10 border border-rose-500/20 rounded-2xl text-rose-300 text-sm max-w-xl mx-auto my-8 text-center">
        <AlertTriangle className="w-8 h-8 text-rose-400 mx-auto mb-2" />
        <p className="font-semibold">{error}</p>
        <button
          onClick={loadAdvisingData}
          className="mt-4 px-4 py-2 bg-rose-600 hover:bg-rose-500 text-white rounded-lg text-xs font-semibold transition"
        >
          Try Again
        </button>
      </div>
    );
  }

  const defaultersCount = mentees.filter((m) => m.is_defaulter).length;
  const pendingRequestsCount = requests.filter((r) => r.status === "SUBMITTED" || r.status === "PENDING").length;

  return (
    <div className="space-y-6">
      {/* ── HEADER SUMMARY ──────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <UserCheck className="w-5 h-5 text-indigo-400" />
            Faculty Advisor & Mentee Oversight
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Monitor academic standing, counsel attendance defaulters, and adjudicate leave requests.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="bg-slate-800/80 border border-slate-700/60 px-4 py-2 rounded-xl text-right">
            <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">Total Mentees</span>
            <span className="text-lg font-black text-indigo-400">{mentees.length}</span>
          </div>
          <div className="bg-slate-800/80 border border-slate-700/60 px-4 py-2 rounded-xl text-right">
            <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">Defaulters (&lt;75%)</span>
            <span className={`text-lg font-black ${defaultersCount > 0 ? "text-rose-400" : "text-emerald-400"}`}>
              {defaultersCount}
            </span>
          </div>
          <div className="bg-slate-800/80 border border-slate-700/60 px-4 py-2 rounded-xl text-right">
            <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">Pending Requests</span>
            <span className="text-lg font-black text-amber-400">{pendingRequestsCount}</span>
          </div>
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

      {/* ── 1. MENTEE DIRECTORY ─────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
        <div className="p-5 border-b border-slate-800">
          <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Users className="w-4 h-4 text-indigo-400" />
            Assigned Student Mentees
          </h2>
        </div>

        {mentees.length === 0 ? (
          <div className="py-12 text-center text-slate-500 text-xs italic">
            No student mentees currently assigned to your mentorship cohort.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Roll Number</th>
                  <th className="py-3 px-4 font-semibold">Student Name</th>
                  <th className="py-3 px-4 font-semibold">Program</th>
                  <th className="py-3 px-4 font-semibold text-center">Semester</th>
                  <th className="py-3 px-4 font-semibold text-center">Cumulative GPA</th>
                  <th className="py-3 px-4 font-semibold text-right">Attendance Standing</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {mentees.map((m, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/30 transition">
                    <td className="py-3.5 px-4 font-mono font-bold text-indigo-400">
                      {m.roll_number}
                    </td>
                    <td className="py-3.5 px-4 text-slate-200 font-medium">
                      <div>{m.full_name}</div>
                      {m.email && <div className="text-[10px] text-slate-500 font-mono">{m.email}</div>}
                    </td>
                    <td className="py-3.5 px-4 text-slate-300 font-semibold">
                      {m.program_code || "B.Sc CS"}
                    </td>
                    <td className="py-3.5 px-4 text-center font-mono text-slate-300">
                      Sem {m.current_semester}
                    </td>
                    <td className="py-3.5 px-4 text-center font-mono font-bold text-slate-200">
                      {m.latest_cgpa ? parseFloat(m.latest_cgpa).toFixed(2) : "—"}
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <StatusBadge status={m.attendance_pct} type="attendance" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── 2. LEAVE & CERTIFICATE REQUEST APPROVAL QUEUE ────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
          <Clock className="w-4 h-4 text-indigo-400" />
          Mentee Absence & Document Review Queue
        </h2>

        {requests.length === 0 ? (
          <p className="text-xs text-slate-500 italic py-6 text-center">
            No pending mentee requests requiring faculty advisor adjudication.
          </p>
        ) : (
          <div className="space-y-3">
            {requests.map((req, idx) => {
              const isPending = req.status === "SUBMITTED" || req.status === "PENDING";
              return (
                <div
                  key={idx}
                  className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-indigo-400">REQ-{req.id}</span>
                      <span className="font-semibold text-white text-xs">{req.student_name || req.roll_number}</span>
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-800 text-slate-300 border border-slate-700">
                        {req.request_type}
                      </span>
                      <StatusBadge status={req.status} />
                    </div>
                    <p className="text-xs text-slate-300">{req.details}</p>
                    <div className="text-[10px] text-slate-500">
                      Submitted on {new Date(req.created_at).toLocaleString()}
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {isPending ? (
                      <>
                        <button
                          onClick={() => openReviewModal(req, "APPROVED")}
                          className="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold transition flex items-center gap-1 shadow-md shadow-emerald-600/20"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Approve
                        </button>
                        <button
                          onClick={() => openReviewModal(req, "REJECTED")}
                          className="px-3.5 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold transition flex items-center gap-1 shadow-md shadow-rose-600/20"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          Reject
                        </button>
                      </>
                    ) : (
                      <div className="text-right text-[11px] text-slate-400">
                        <span>Adjudicated: <strong className="text-white">{req.status}</strong></span>
                        {req.reviewer_notes && (
                          <div className="text-[10px] text-slate-500 italic max-w-xs">{req.reviewer_notes}</div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* ── MODAL: REQUEST REVIEW CONFIRMATION ────────────────────────────── */}
      {reviewModalItem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setReviewModalItem(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-2">
              {reviewStatus === "APPROVED" ? "Approve" : "Reject"} Mentee Request (REQ-{reviewModalItem.id})
            </h3>
            <p className="text-xs text-slate-400 mb-4">
              {reviewModalItem.student_name} &bull; {reviewModalItem.request_type}
            </p>

            <form onSubmit={handleReviewSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Advisor Remarks / Justification
                </label>
                <textarea
                  rows={3}
                  value={reviewerNotes}
                  onChange={(e) => setReviewerNotes(e.target.value)}
                  placeholder="Optional review notes entered into institutional audit log..."
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => setReviewModalItem(null)}
                  className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={reviewLoading}
                  className={`flex-1 py-2.5 rounded-xl text-xs font-bold text-white transition shadow-lg ${
                    reviewStatus === "APPROVED"
                      ? "bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/30"
                      : "bg-rose-600 hover:bg-rose-500 shadow-rose-600/30"
                  }`}
                >
                  {reviewLoading ? "Submitting..." : `Confirm ${reviewStatus}`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
