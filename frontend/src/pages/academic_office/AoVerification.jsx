/**
 * frontend/src/pages/academic_office/AoVerification.jsx
 * Academic Office Portal - Tab 4: External Verification, Student Requests & CSV Reports
 * Features: Direct external credential verification queue, student document requests
 * (with 503 maintenance resilience), and regulatory accreditation CSV report exports.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  ShieldCheck, FileText, Download, CheckCircle2, XCircle,
  AlertCircle, Clock, Filter, X, RefreshCw
} from "lucide-react";
import { apiRequest, downloadPdf } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function AoVerification() {
  const [activeTab, setActiveTab] = useState("external"); // "external" | "requests" | "reports"

  // External Verification Queue
  const [verifications, setVerifications] = useState([]);
  const [verifFilter, setVerifFilter] = useState("");
  const [selectedVerif, setSelectedVerif] = useState(null);
  const [verifStatus, setVerifStatus] = useState("VERIFIED");
  const [verifRemarks, setVerifRemarks] = useState("");

  // Student Document Requests (Finance Module)
  const [docRequests, setDocRequests] = useState([]);
  const [selectedReq, setSelectedReq] = useState(null);
  const [reqStatus, setReqStatus] = useState("APPROVED");
  const [reqNotes, setReqNotes] = useState("");
  const [reqMaintenance, setReqMaintenance] = useState(false);

  // Regulatory Reports
  const [reportType, setReportType] = useState("pass_percentage");
  const [reportSemId, setReportSemId] = useState("1");
  const [semesters, setSemesters] = useState([]);
  const [exportingReport, setExportingReport] = useState(false);

  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setFeedback(null);
    setReqMaintenance(false);
    try {
      const [vRes, semRes] = await Promise.all([
        apiRequest(`/api/exams/verifications${verifFilter ? `?status=${verifFilter}` : ""}`),
        apiRequest("/api/academics/semesters"),
      ]);
      setVerifications(vRes || []);
      setSemesters(semRes?.semesters || []);
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to load verifications." });
    }

    // Load student document requests with fault-isolation
    try {
      const reqRes = await apiRequest("/api/finance/requests");
      setDocRequests(reqRes?.requests || []);
    } catch (err) {
      if (err.status === 503 || err.isMaintenance) {
        setReqMaintenance(true);
      }
    } finally {
      setLoading(false);
    }
  }, [verifFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Process External Verification
  const handleProcessVerification = async (e) => {
    e.preventDefault();
    if (!selectedVerif) return;
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/exams/verifications/${selectedVerif.id}`, {
        method: "PATCH",
        body: {
          status: verifStatus,
          remarks: verifRemarks.trim() || undefined,
        },
      });
      setFeedback({
        type: "success",
        message: `Verification ${selectedVerif.verification_code} marked as ${verifStatus}.`,
      });
      setSelectedVerif(null);
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to process verification." });
    } finally {
      setActionLoading(false);
    }
  };

  // Review Office Document Request
  const handleReviewDocRequest = async (e) => {
    e.preventDefault();
    if (!selectedReq) return;
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/finance/requests/${selectedReq.id}`, {
        method: "PATCH",
        body: {
          status: reqStatus,
          reviewer_notes: reqNotes.trim() || undefined,
        },
      });
      setFeedback({
        type: "success",
        message: `Student request REQ-${selectedReq.id} marked as ${reqStatus}.`,
      });
      setSelectedReq(null);
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to update request." });
    } finally {
      setActionLoading(false);
    }
  };

  // Export CSV Report
  const handleExportCsv = async () => {
    setExportingReport(true);
    setFeedback(null);
    try {
      const url = `/api/exams/reports/export?report_type=${reportType}&semester_id=${reportSemId}`;
      const res = await fetch(url, { credentials: "include" });
      if (!res.ok) {
        throw new Error("Failed to export report CSV.");
      }
      const blob = await res.blob();
      const blobUrl = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = `report_${reportType}_sem${reportSemId}.csv`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(blobUrl);

      setFeedback({ type: "success", message: `Report "${reportType}" exported successfully.` });
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Report export failed." });
    } finally {
      setExportingReport(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Verification & Accreditation Portal...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* ── HEADER & TAB SELECTOR ───────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-indigo-400" />
            Verification, Student Requests & Reports
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Process background verifications, review institutional certificates, and export regulatory CSVs.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 bg-slate-800/80 p-1.5 rounded-xl border border-slate-700/60">
          {[
            { id: "external", label: "External Verifications", icon: ShieldCheck },
            { id: "requests", label: "Document Requests", icon: FileText },
            { id: "reports", label: "Accreditation CSVs", icon: Download },
          ].map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  activeTab === tab.id
                    ? "bg-indigo-600 text-white shadow"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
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

      {/* ── 1. EXTERNAL DIRECT VERIFICATIONS QUEUE ───────────────────────── */}
      {activeTab === "external" && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-indigo-400" />
                Third-Party Background Credential Verification
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">Verification requests submitted by background verification agencies.</p>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-400">Filter:</span>
              <select
                value={verifFilter}
                onChange={(e) => setVerifFilter(e.target.value)}
                className="bg-slate-800 border border-slate-700 rounded-xl px-2.5 py-1 text-xs text-white"
              >
                <option value="">All Statuses</option>
                <option value="PENDING">PENDING</option>
                <option value="VERIFIED">VERIFIED</option>
                <option value="REJECTED">REJECTED</option>
              </select>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Verification Code</th>
                  <th className="py-3 px-4 font-semibold">Candidate Roll No</th>
                  <th className="py-3 px-4 font-semibold">Requesting Org</th>
                  <th className="py-3 px-4 font-semibold">Official Contact</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Adjudication</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {verifications.map((v) => (
                  <tr key={v.id} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-4 font-mono font-bold text-indigo-400">
                      {v.verification_code}
                    </td>
                    <td className="py-3 px-4 font-mono font-bold text-slate-200">
                      {v.roll_number || v.student_id}
                    </td>
                    <td className="py-3 px-4 text-slate-100 font-medium">
                      {v.requester_org}
                    </td>
                    <td className="py-3 px-4 text-slate-400 font-mono text-[11px]">
                      {v.requester_email}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge status={v.status} />
                    </td>
                    <td className="py-3 px-4 text-right">
                      {v.status === "PENDING" ? (
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            onClick={() => {
                              setSelectedVerif(v);
                              setVerifStatus("VERIFIED");
                              setVerifRemarks("");
                            }}
                            className="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-[11px] font-semibold transition"
                          >
                            Verify
                          </button>
                          <button
                            onClick={() => {
                              setSelectedVerif(v);
                              setVerifStatus("REJECTED");
                              setVerifRemarks("");
                            }}
                            className="px-2.5 py-1 rounded-lg bg-rose-600 hover:bg-rose-500 text-white text-[11px] font-semibold transition"
                          >
                            Reject
                          </button>
                        </div>
                      ) : (
                        <span className="text-[11px] text-slate-500">Completed</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ── 2. STUDENT DOCUMENT REQUESTS QUEUE ───────────────────────────── */}
      {activeTab === "requests" && (
        <div>
          {reqMaintenance ? (
            <ModuleUnavailable module="Finance & Requests" onRetry={loadData} />
          ) : (
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
              <div>
                <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <FileText className="w-4 h-4 text-indigo-400" />
                  Bonafide & Revaluation Certificate Queue
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">Adjudicate student certificate requests routed to Academic Office.</p>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                      <th className="py-3 px-4 font-semibold">Request ID</th>
                      <th className="py-3 px-4 font-semibold">Candidate</th>
                      <th className="py-3 px-4 font-semibold">Type</th>
                      <th className="py-3 px-4 font-semibold">Details / Purpose</th>
                      <th className="py-3 px-4 font-semibold">Status</th>
                      <th className="py-3 px-4 font-semibold text-right">Review</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {docRequests.map((r) => (
                      <tr key={r.id} className="hover:bg-slate-800/30 transition">
                        <td className="py-3 px-4 font-mono font-bold text-indigo-400">REQ-{r.id}</td>
                        <td className="py-3 px-4 font-semibold text-slate-200">{r.roll_number}</td>
                        <td className="py-3 px-4"><StatusBadge status={r.request_type} /></td>
                        <td className="py-3 px-4 text-slate-300 max-w-xs">{r.details}</td>
                        <td className="py-3 px-4"><StatusBadge status={r.status} /></td>
                        <td className="py-3 px-4 text-right">
                          {r.status === "SUBMITTED" || r.status === "PENDING" ? (
                            <div className="flex items-center justify-end gap-1.5">
                              <button
                                onClick={() => {
                                  setSelectedReq(r);
                                  setReqStatus("APPROVED");
                                  setReqNotes("");
                                }}
                                className="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-[11px] font-semibold transition"
                              >
                                Approve
                              </button>
                              <button
                                onClick={() => {
                                  setSelectedReq(r);
                                  setReqStatus("REJECTED");
                                  setReqNotes("");
                                }}
                                className="px-2.5 py-1 rounded-lg bg-rose-600 hover:bg-rose-500 text-white text-[11px] font-semibold transition"
                              >
                                Reject
                              </button>
                            </div>
                          ) : (
                            <span className="text-[11px] text-slate-500">Adjudicated</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── 3. ACCREDITATION & REGULATORY CSV REPORTS ─────────────────────── */}
      {activeTab === "reports" && (
        <div className="max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-600/10 border border-indigo-500/20 text-indigo-400 flex items-center justify-center">
              <Download className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider">
                Regulatory, NAAC & Accreditation CSV Exports
              </h2>
              <p className="text-xs text-slate-400">Stream official institution-wide tabular metrics for regulatory filings.</p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 pt-2">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Report Type *
              </label>
              <select
                value={reportType}
                onChange={(e) => setReportType(e.target.value)}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              >
                <option value="pass_percentage">Pass Percentage Breakdown</option>
                <option value="defaulters">Attendance Defaulters List (&lt;75%)</option>
                <option value="cgpa_summary">CGPA Cohort Distribution</option>
                <option value="enrollment_summary">Enrollment Summary Matrix</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Semester *
              </label>
              <select
                value={reportSemId}
                onChange={(e) => setReportSemId(e.target.value)}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              >
                {semesters.map((s) => (
                  <option key={s.id} value={s.id}>{s.code}</option>
                ))}
              </select>
            </div>
          </div>

          <button
            onClick={handleExportCsv}
            disabled={exportingReport}
            className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow"
          >
            <Download className="w-4 h-4" />
            {exportingReport ? "Generating CSV Stream..." : "Export Official CSV Report"}
          </button>
        </div>
      )}

      {/* ── MODAL: ADJUDICATE VERIFICATION ───────────────────────────────── */}
      {selectedVerif && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setSelectedVerif(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1">
              Adjudicate Verification ({selectedVerif.verification_code})
            </h3>
            <p className="text-xs text-slate-400 mb-4">{selectedVerif.requester_org}</p>

            <form onSubmit={handleProcessVerification} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Determination *
                </label>
                <select
                  value={verifStatus}
                  onChange={(e) => setVerifStatus(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                >
                  <option value="VERIFIED">VERIFIED (Record Authentic)</option>
                  <option value="REJECTED">REJECTED (Discrepancy / Inauthentic)</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Officer Remarks
                </label>
                <textarea
                  rows={3}
                  placeholder="Official verification resolution notes..."
                  value={verifRemarks}
                  onChange={(e) => setVerifRemarks(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500"
                />
              </div>

              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => setSelectedVerif(null)}
                  className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="flex-1 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold transition"
                >
                  Submit Determination
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: REVIEW DOCUMENT REQUEST ───────────────────────────────── */}
      {selectedReq && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setSelectedReq(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1">
              Review Request REQ-{selectedReq.id} ({selectedReq.request_type})
            </h3>
            <p className="text-xs text-slate-400 mb-4">{selectedReq.roll_number}</p>

            <form onSubmit={handleReviewDocRequest} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Status *
                </label>
                <select
                  value={reqStatus}
                  onChange={(e) => setReqStatus(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                >
                  <option value="APPROVED">APPROVED</option>
                  <option value="REJECTED">REJECTED</option>
                  <option value="COMPLETED">COMPLETED</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Reviewer Notes
                </label>
                <textarea
                  rows={3}
                  placeholder="Official certificate dispatch or rejection reasons..."
                  value={reqNotes}
                  onChange={(e) => setReqNotes(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500"
                />
              </div>

              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => setSelectedReq(null)}
                  className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="flex-1 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold transition"
                >
                  Confirm Review
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
