/**
 * frontend/src/pages/auth/PublicVerifyPage.jsx
 * Public Degree & Credential Direct Verification Portal.
 * External employers and background agencies can submit verification requests or lookup status by verification code.
 */
import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ShieldCheck, Search, Send, ArrowLeft, CheckCircle2, Clock, AlertCircle } from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";

export default function PublicVerifyPage() {
  const [activeTab, setActiveTab] = useState("lookup"); // "lookup" or "submit"

  // Lookup state
  const [lookupCode, setLookupCode] = useState("");
  const [lookupLoading, setLookupLoading] = useState(false);
  const [lookupResult, setLookupResult] = useState(null);
  const [lookupError, setLookupError] = useState("");

  // Submit request state
  const [formData, setFormData] = useState({
    roll_number: "",
    requester_org: "",
    requester_email: "",
  });
  const [submitLoading, setSubmitLoading] = useState(false);
  const [submitSuccess, setSubmitSuccess] = useState(null);
  const [submitError, setSubmitError] = useState("");

  const handleLookup = async (e) => {
    e.preventDefault();
    if (!lookupCode.trim()) return;
    setLookupLoading(true);
    setLookupError("");
    setLookupResult(null);

    try {
      const data = await apiRequest(`/api/exams/public/verify/${encodeURIComponent(lookupCode.trim())}`);
      setLookupResult(data);
    } catch (err) {
      setLookupError(err.message || "Invalid verification code or record not found.");
    } finally {
      setLookupLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitLoading(true);
    setSubmitError("");
    setSubmitSuccess(null);

    try {
      const data = await apiRequest("/api/exams/public/verify", {
        method: "POST",
        body: formData,
      });
      setSubmitSuccess(data);
      setFormData({ roll_number: "", requester_org: "", requester_email: "" });
    } catch (err) {
      setSubmitError(err.message || "Failed to submit verification request.");
    } finally {
      setSubmitLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col justify-between p-4 sm:p-6 lg:p-8">
      {/* Top Header */}
      <header className="max-w-4xl w-full mx-auto flex items-center justify-between pb-6 border-b border-slate-800">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center font-bold">
            <ShieldCheck className="w-6 h-6 text-indigo-400" />
          </div>
          <div>
            <h1 className="text-base font-bold text-white tracking-wide">Technical University of Košice (TUKE)</h1>
            <p className="text-xs uppercase tracking-wider text-slate-400">Office of the Controller of Examinations</p>
          </div>
        </div>

        <Link
          to="/login"
          className="inline-flex items-center gap-2 text-xs font-medium text-slate-400 hover:text-indigo-400 transition"
        >
          <ArrowLeft className="w-4 h-4" />
          Portal Login
        </Link>
      </header>

      {/* Main Container */}
      <main className="max-w-3xl w-full mx-auto my-8">
        <div className="text-center mb-8">
          <span className="inline-block px-3 py-1 rounded-full text-xs font-semibold bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 mb-3">
            Public Credential Verification
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Official TUKE Degree & Grade Verification
          </h2>
          <p className="text-sm text-slate-400 max-w-lg mx-auto mt-2">
            Third-party employers, credential verification agencies, and universities can verify authentic institutional records issued by TUKE.
          </p>
        </div>

        {/* Tab Switcher */}
        <div className="flex border-b border-slate-800 mb-8 justify-center gap-8">
          <button
            onClick={() => setActiveTab("lookup")}
            className={`pb-3 text-sm font-semibold transition border-b-2 flex items-center gap-2 ${
              activeTab === "lookup"
                ? "border-indigo-500 text-indigo-400"
                : "border-transparent text-slate-400 hover:text-slate-200"
            }`}
          >
            <Search className="w-4 h-4" />
            Lookup Verification Code
          </button>
          <button
            onClick={() => setActiveTab("submit")}
            className={`pb-3 text-sm font-semibold transition border-b-2 flex items-center gap-2 ${
              activeTab === "submit"
                ? "border-indigo-500 text-indigo-400"
                : "border-transparent text-slate-400 hover:text-slate-200"
            }`}
          >
            <Send className="w-4 h-4" />
            Submit New Request
          </button>
        </div>

        {/* TAB 1: LOOKUP BY VERIFICATION CODE */}
        {activeTab === "lookup" && (
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 sm:p-8 shadow-xl">
            <form onSubmit={handleLookup} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                  Institutional Verification Code
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={lookupCode}
                    onChange={(e) => setLookupCode(e.target.value)}
                    placeholder="e.g. VER-2026-A1B2C3D4"
                    required
                    className="flex-1 bg-slate-800/80 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent font-mono tracking-wider uppercase"
                  />
                  <button
                    type="submit"
                    disabled={lookupLoading}
                    className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-sm font-semibold transition flex items-center gap-2 shadow-lg shadow-indigo-600/20"
                  >
                    {lookupLoading ? "Searching..." : "Lookup"}
                  </button>
                </div>
              </div>
            </form>

            {lookupError && (
              <div className="mt-6 p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-sm flex items-start gap-3">
                <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
                <div>
                  <p className="font-semibold">Verification Record Not Found</p>
                  <p className="text-xs text-rose-300/80 mt-1">{lookupError}</p>
                </div>
              </div>
            )}

            {lookupResult && (
              <div className="mt-6 border border-slate-700/60 rounded-xl p-6 bg-slate-800/40">
                <div className="flex items-center justify-between pb-4 border-b border-slate-700/60 mb-4">
                  <div>
                    <span className="text-[11px] font-mono uppercase text-slate-400">Record ID</span>
                    <h4 className="font-mono text-sm font-bold text-white">{lookupResult.verification_code}</h4>
                  </div>
                  <StatusBadge status={lookupResult.status} />
                </div>

                {lookupResult.status === "VERIFIED" ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
                    <div>
                      <p className="text-xs text-slate-400">Student Name</p>
                      <p className="font-semibold text-slate-100">{lookupResult.student_name}</p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-400">Awarded Program</p>
                      <p className="font-semibold text-slate-100">{lookupResult.program}</p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-400">Batch Year</p>
                      <p className="font-semibold text-slate-100">{lookupResult.batch_year || "N/A"}</p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-400">Verification Outcome</p>
                      <div className="flex items-center gap-1.5 text-emerald-400 font-semibold text-sm">
                        <CheckCircle2 className="w-4 h-4" /> Authenticated by TUKE Examination Board
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="p-4 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-300 text-sm">
                    <div className="flex items-center gap-2 mb-1 font-semibold">
                      <Clock className="w-4 h-4 text-amber-400" />
                      Status: {lookupResult.status}
                    </div>
                    <p className="text-xs text-amber-300/80">
                      {lookupResult.message || "This request is pending official examination controller verification."}
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* TAB 2: SUBMIT NEW VERIFICATION */}
        {activeTab === "submit" && (
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 sm:p-8 shadow-xl">
            {submitSuccess ? (
              <div className="text-center py-6">
                <div className="w-14 h-14 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center mx-auto mb-4 border border-emerald-500/30">
                  <CheckCircle2 className="w-8 h-8" />
                </div>
                <h3 className="text-lg font-bold text-white mb-2">Verification Request Queued</h3>
                <p className="text-sm text-slate-300 max-w-md mx-auto mb-6">
                  {submitSuccess.message}
                </p>
                <button
                  onClick={() => setSubmitSuccess(null)}
                  className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-sm font-semibold transition"
                >
                  Submit Another Request
                </button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                    Candidate Roll Number *
                  </label>
                  <input
                    type="text"
                    value={formData.roll_number}
                    onChange={(e) => setFormData({ ...formData, roll_number: e.target.value })}
                    placeholder="e.g. 23INF001"
                    required
                    className="w-full bg-slate-800/80 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono uppercase"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                    Requesting Organization / Agency *
                  </label>
                  <input
                    type="text"
                    value={formData.requester_org}
                    onChange={(e) => setFormData({ ...formData, requester_org: e.target.value })}
                    placeholder="e.g. Infosys Talent Verification / First Advantage"
                    required
                    className="w-full bg-slate-800/80 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                    Official Requester Email *
                  </label>
                  <input
                    type="email"
                    value={formData.requester_email}
                    onChange={(e) => setFormData({ ...formData, requester_email: e.target.value })}
                    placeholder="verifications@company.com"
                    required
                    className="w-full bg-slate-800/80 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                  <p className="text-[11px] text-slate-500 mt-1">
                    Formal verification report and tracking code will be dispatched to this organizational address.
                  </p>
                </div>

                {submitError && (
                  <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-center gap-2">
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    {submitError}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={submitLoading}
                  className="w-full mt-2 py-3 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-sm font-semibold transition flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/25"
                >
                  <Send className="w-4 h-4" />
                  {submitLoading ? "Submitting..." : "Submit for CoE Direct Verification"}
                </button>
              </form>
            )}
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="text-center py-4 border-t border-slate-800/80 text-xs text-slate-500">
        TUKE Study Office &bull; Tamper-Evident SHA-256 Audit Trail &bull; &copy; {new Date().getFullYear()} TUKE
      </footer>
    </div>
  );
}
