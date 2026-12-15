/**
 * frontend/src/pages/student/StudentFees.jsx
 * Student Portal - Tab 4: Fees & Requests
 * Features: Itemized semester fee ledgers, atomic online fee payment modal,
 * downloadable official PDF payment receipts, and document/certificate workflow requests.
 * Fault isolation: Displays ModuleUnavailable on 503 maintenance mode.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  CreditCard, Download, ShieldCheck, AlertCircle, CheckCircle2,
  FileCheck, Clock, PlusCircle, RefreshCw, X
} from "lucide-react";
import { apiRequest, downloadPdf } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function StudentFees() {
  const [feesData, setFeesData] = useState(null);
  const [receipts, setReceipts] = useState([]);
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);

  // Pay Modal State
  const [payModalItem, setPayModalItem] = useState(null);
  const [payAmount, setPayAmount] = useState("");
  const [paymentMethod, setPaymentMethod] = useState("UPI");
  const [payLoading, setPayLoading] = useState(false);
  const [paySuccessMsg, setPaySuccessMsg] = useState(null);
  const [payErrorMsg, setPayErrorMsg] = useState(null);

  // New Request Form State
  const [requestType, setRequestType] = useState("BONAFIDE");
  const [requestDetails, setRequestDetails] = useState("");
  const [submittingRequest, setSubmittingRequest] = useState(false);
  const [requestFeedback, setRequestFeedback] = useState(null);

  // Receipt Download State
  const [downloadingReceiptId, setDownloadingReceiptId] = useState(null);

  const loadFinanceData = useCallback(async () => {
    setLoading(true);
    setError(null);
    setIsMaintenance(false);
    try {
      const [feesRes, receiptsRes, requestsRes] = await Promise.all([
        apiRequest("/api/finance/student/fees"),
        apiRequest("/api/finance/student/receipts"),
        apiRequest("/api/finance/student/requests"),
      ]);
      setFeesData(feesRes);
      setReceipts(receiptsRes?.receipts || []);
      setRequests(requestsRes?.requests || []);
    } catch (err) {
      if (err.isMaintenance || err.status === 503) {
        setIsMaintenance(true);
      } else {
        setError(err.message || "Failed to load financial records.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadFinanceData();
  }, [loadFinanceData]);

  const openPayModal = (item) => {
    setPayModalItem(item);
    setPayAmount(String(item.balance || item.amount_due));
    setPaymentMethod("UPI");
    setPaySuccessMsg(null);
    setPayErrorMsg(null);
  };

  const handleProcessPayment = async (e) => {
    e.preventDefault();
    if (!payModalItem) return;
    setPayLoading(true);
    setPayErrorMsg(null);
    setPaySuccessMsg(null);

    try {
      const parsedAmount = parseFloat(payAmount);
      if (isNaN(parsedAmount) || parsedAmount <= 0) {
        throw new Error("Please enter a valid positive payment amount.");
      }

      const res = await apiRequest("/api/finance/student/pay", {
        method: "POST",
        body: {
          ledger_id: payModalItem.id,
          amount: parsedAmount,
          payment_method: paymentMethod,
        },
      });

      setPaySuccessMsg(`Payment of €${parsedAmount.toLocaleString()} completed successfully! Receipt #${res.receipt?.receipt_number || "generated"}.`);
      await loadFinanceData();
      setTimeout(() => {
        setPayModalItem(null);
        setPaySuccessMsg(null);
      }, 1500);
    } catch (err) {
      setPayErrorMsg(err.message || "Payment transaction failed. Please check ledger balance.");
    } finally {
      setPayLoading(false);
    }
  };

  const handleDownloadReceipt = async (receipt) => {
    setDownloadingReceiptId(receipt.id);
    try {
      await downloadPdf(
        `/api/finance/student/receipts/${receipt.id}/pdf`,
        `Receipt_${receipt.receipt_number}.pdf`
      );
    } catch (err) {
      alert(err.message || "Failed to download receipt PDF.");
    } finally {
      setDownloadingReceiptId(null);
    }
  };

  const handleSubmitRequest = async (e) => {
    e.preventDefault();
    if (!requestDetails.trim()) return;
    setSubmittingRequest(true);
    setRequestFeedback(null);

    try {
      await apiRequest("/api/finance/student/requests", {
        method: "POST",
        body: {
          request_type: requestType,
          details: requestDetails.trim(),
        },
      });
      setRequestFeedback({
        type: "success",
        message: `Your ${requestType} certificate/document request has been submitted for official approval.`,
      });
      setRequestDetails("");
      // Refresh requests list
      const updated = await apiRequest("/api/finance/student/requests");
      setRequests(updated?.requests || []);
    } catch (err) {
      setRequestFeedback({
        type: "error",
        message: err.message || "Failed to submit request.",
      });
    } finally {
      setSubmittingRequest(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Financial Ledgers & Requests...</p>
      </div>
    );
  }

  if (isMaintenance) {
    return <ModuleUnavailable module="Finance & Requests" onRetry={loadFinanceData} />;
  }

  if (error) {
    return (
      <div className="p-6 bg-rose-500/10 border border-rose-500/20 rounded-2xl text-rose-300 text-sm max-w-xl mx-auto my-8 text-center">
        <AlertCircle className="w-8 h-8 text-rose-400 mx-auto mb-2" />
        <p className="font-semibold">{error}</p>
        <button
          onClick={loadFinanceData}
          className="mt-4 px-4 py-2 bg-rose-600 hover:bg-rose-500 text-white rounded-lg text-xs font-semibold transition"
        >
          Try Again
        </button>
      </div>
    );
  }

  const { summary = {}, semesters = [] } = feesData || {};

  return (
    <div className="space-y-6">
      {/* ── 1. SUMMARY CARDS ─────────────────────────────────────────────── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Total Assessed Fees</span>
          <div className="text-2xl font-black text-white mt-1">
            €{(summary.total_due || 0).toLocaleString()}
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5">Program & Examination Ledgers</p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Total Settled</span>
          <div className="text-2xl font-black text-emerald-400 mt-1">
            €{(summary.total_paid || 0).toLocaleString()}
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5">Verified Bank Credits</p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Outstanding Balance</span>
          <div className={`text-2xl font-black mt-1 ${summary.total_balance > 0 ? "text-rose-400" : "text-slate-300"}`}>
            €{(summary.total_balance || 0).toLocaleString()}
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {summary.total_balance > 0 ? "Requires Immediate Settlement" : "Zero Balance"}
          </p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl flex items-center justify-between">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Fee Clearance</span>
            <div className="mt-1">
              <StatusBadge status={summary.all_cleared ? "PAID" : "UNPAID"} />
            </div>
            <p className="text-[11px] text-slate-500 mt-1">
              {summary.all_cleared ? "Hall ticket fee-gate satisfied" : "Blocks examination hall ticket"}
            </p>
          </div>
          <div className={`w-10 h-10 rounded-xl flex items-center justify-center border ${
            summary.all_cleared
              ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-400"
              : "bg-rose-500/10 border-rose-500/20 text-rose-400"
          }`}>
            <ShieldCheck className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* ── 2. ITEMIZED SEMESTER FEE LEDGERS ─────────────────────────────── */}
      <div className="space-y-4">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
          <CreditCard className="w-4 h-4 text-indigo-400" />
          Itemized Semester Fee Ledgers
        </h2>

        {semesters.length === 0 ? (
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center text-slate-500 italic">
            No fee ledger records generated for your account.
          </div>
        ) : (
          semesters.map((sem, sIdx) => (
            <div key={sIdx} className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
              <div className="p-4 bg-slate-800/40 border-b border-slate-800 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-bold text-white">{sem.semester_code}</h3>
                  {sem.is_active && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                      Active Semester
                    </span>
                  )}
                </div>
                <div className="text-xs text-slate-400 flex items-center gap-4">
                  <span>Due: €{sem.subtotal_due.toLocaleString()}</span>
                  <span>Paid: €{sem.subtotal_paid.toLocaleString()}</span>
                  <span className={`font-bold ${sem.subtotal_balance > 0 ? "text-rose-400" : "text-emerald-400"}`}>
                    Balance: €{sem.subtotal_balance.toLocaleString()}
                  </span>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="bg-slate-800/20 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                      <th className="py-2.5 px-4 font-semibold">Fee Category</th>
                      <th className="py-2.5 px-4 font-semibold text-right">Amount Assessed</th>
                      <th className="py-2.5 px-4 font-semibold text-right">Amount Paid</th>
                      <th className="py-2.5 px-4 font-semibold text-right">Balance</th>
                      <th className="py-2.5 px-4 font-semibold">Due Date</th>
                      <th className="py-2.5 px-4 font-semibold">Status</th>
                      <th className="py-2.5 px-4 font-semibold text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {sem.items.map((item, iIdx) => (
                      <tr key={iIdx} className="hover:bg-slate-800/30 transition">
                        <td className="py-3 px-4 font-semibold text-slate-200">
                          {item.fee_category}
                        </td>
                        <td className="py-3 px-4 text-right font-mono text-slate-300">
                          €{item.amount_due.toLocaleString()}
                        </td>
                        <td className="py-3 px-4 text-right font-mono text-emerald-400">
                          €{item.amount_paid.toLocaleString()}
                        </td>
                        <td className="py-3 px-4 text-right font-mono font-bold text-slate-100">
                          €{item.balance.toLocaleString()}
                        </td>
                        <td className="py-3 px-4 text-slate-400">
                          {item.due_date ? new Date(item.due_date).toLocaleDateString() : "—"}
                        </td>
                        <td className="py-3 px-4">
                          <StatusBadge status={item.status} />
                        </td>
                        <td className="py-3 px-4 text-right">
                          {item.balance > 0 && item.status !== "PAID" && item.status !== "WAIVED" ? (
                            <button
                              onClick={() => openPayModal(item)}
                              className="px-3 py-1 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg text-[11px] font-semibold transition shadow-md shadow-indigo-600/20"
                            >
                              Pay Online
                            </button>
                          ) : (
                            <span className="text-[11px] text-emerald-400 font-semibold flex items-center justify-end gap-1">
                              <CheckCircle2 className="w-3.5 h-3.5" /> Cleared
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))
        )}
      </div>

      {/* ── 3. PAYMENT RECEIPTS HISTORY ──────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2">
          <FileCheck className="w-4 h-4 text-indigo-400" />
          Official Payment Receipts & Audit Slips
        </h2>

        {receipts.length === 0 ? (
          <p className="text-xs text-slate-500 italic py-4">No completed payment receipts found on record.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Receipt Number</th>
                  <th className="py-3 px-4 font-semibold">Payment Date</th>
                  <th className="py-3 px-4 font-semibold">Category</th>
                  <th className="py-3 px-4 font-semibold text-right">Amount Paid</th>
                  <th className="py-3 px-4 font-semibold">Method</th>
                  <th className="py-3 px-4 font-semibold">Transaction Reference</th>
                  <th className="py-3 px-4 font-semibold text-right">PDF Receipt</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {receipts.map((rcpt, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-4 font-mono font-bold text-indigo-400">
                      {rcpt.receipt_number}
                    </td>
                    <td className="py-3 px-4 text-slate-300">
                      {rcpt.paid_at ? new Date(rcpt.paid_at).toLocaleString() : "—"}
                    </td>
                    <td className="py-3 px-4 font-semibold text-slate-200">
                      {rcpt.fee_category || "Institutional Fee"}
                    </td>
                    <td className="py-3 px-4 text-right font-mono font-bold text-emerald-400">
                      €{rcpt.amount.toLocaleString()}
                    </td>
                    <td className="py-3 px-4">
                      <span className="px-2 py-0.5 rounded font-mono text-[10px] bg-slate-800 text-slate-300 border border-slate-700">
                        {rcpt.payment_method}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px] text-slate-400">
                      {rcpt.transaction_ref}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => handleDownloadReceipt(rcpt)}
                        disabled={downloadingReceiptId === rcpt.id}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 hover:text-white border border-slate-700 transition disabled:opacity-50 text-[11px] font-medium"
                      >
                        <Download className="w-3.5 h-3.5" />
                        {downloadingReceiptId === rcpt.id ? "Downloading..." : "PDF Receipt"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── 4. STUDENT DOCUMENT & CERTIFICATE REQUESTS ───────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Submit Form */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl h-fit">
          <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-2 flex items-center gap-2">
            <PlusCircle className="w-4 h-4 text-indigo-400" />
            Submit Certificate Request
          </h2>
          <p className="text-xs text-slate-400 mb-4">
            Apply for Bonafide certificates, revaluation, duplicate ID, or duty leave.
          </p>

          {requestFeedback && (
            <div className={`p-3 rounded-xl border text-xs mb-4 ${
              requestFeedback.type === "success"
                ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-300"
                : "bg-rose-500/10 border-rose-500/20 text-rose-300"
            }`}>
              {requestFeedback.message}
            </div>
          )}

          <form onSubmit={handleSubmitRequest} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                Request Category *
              </label>
              <select
                value={requestType}
                onChange={(e) => setRequestType(e.target.value)}
                className="w-full bg-slate-800/80 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="BONAFIDE">Bonafide Certificate (Academic Office)</option>
                <option value="REVALUATION">Paper Revaluation (Exam Cell)</option>
                <option value="DUPLICATE_ID">Duplicate ID Card (Admin Office)</option>
                <option value="LEAVE">Leave / On-Duty Absence (Advisor)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                Specific Purpose / Reason *
              </label>
              <textarea
                value={requestDetails}
                onChange={(e) => setRequestDetails(e.target.value)}
                rows={3}
                placeholder="State the institutional reason or attached requirements..."
                required
                className="w-full bg-slate-800/80 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <button
              type="submit"
              disabled={submittingRequest}
              className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs font-semibold transition flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/25"
            >
              {submittingRequest ? "Submitting..." : "Submit Formal Request"}
            </button>
          </form>
        </div>

        {/* Requests List */}
        <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
          <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2">
            <Clock className="w-4 h-4 text-indigo-400" />
            Track Submitted Requests
          </h2>

          {requests.length === 0 ? (
            <p className="text-xs text-slate-500 italic py-8 text-center">No student document requests submitted yet.</p>
          ) : (
            <div className="space-y-3">
              {requests.map((req, idx) => (
                <div key={idx} className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 flex flex-col justify-between">
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-indigo-400">REQ-{req.id}</span>
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-800 text-slate-300 border border-slate-700">
                          {req.request_type}
                        </span>
                      </div>
                      <p className="text-xs text-slate-200 mt-1">{req.details}</p>
                    </div>
                    <StatusBadge status={req.status} />
                  </div>

                  {req.reviewer_notes && (
                    <div className="mt-2 p-2.5 rounded-lg bg-slate-800/80 border border-slate-700/60 text-[11px] text-slate-300">
                      <span className="font-semibold text-indigo-300">Officer Remark:</span> {req.reviewer_notes}
                    </div>
                  )}

                  <div className="pt-2 mt-2 border-t border-slate-800/60 flex items-center justify-between text-[10px] text-slate-500">
                    <span>Submitted: {new Date(req.created_at).toLocaleDateString()}</span>
                    <span>Routing: {req.target_role || "ADMIN"}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* ── 5. ATOMIC ONLINE PAYMENT MODAL ──────────────────────────────── */}
      {payModalItem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setPayModalItem(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center">
                <CreditCard className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">Online Fee Payment</h3>
                <p className="text-xs text-slate-400">Autonomous Instant Settlement Gateway</p>
              </div>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-800/60 border border-slate-700 mb-4 text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-400">Category:</span>
                <span className="font-semibold text-white">{payModalItem.fee_category}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Total Assessed:</span>
                <span className="font-mono text-slate-200">€{payModalItem.amount_due.toLocaleString()}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Current Balance:</span>
                <span className="font-mono font-bold text-rose-400">€{payModalItem.balance.toLocaleString()}</span>
              </div>
            </div>

            {payErrorMsg && (
              <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs mb-4 flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                {payErrorMsg}
              </div>
            )}

            {paySuccessMsg && (
              <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs mb-4 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                {paySuccessMsg}
              </div>
            )}

            <form onSubmit={handleProcessPayment} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Payment Amount (€) *
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="1"
                  max={payModalItem.balance}
                  value={payAmount}
                  onChange={(e) => setPayAmount(e.target.value)}
                  required
                  className="w-full bg-slate-800/80 border border-slate-700 rounded-xl px-4 py-2.5 text-sm font-mono font-bold text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Simulated Payment Method *
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {["UPI", "CARD", "NETBANKING"].map((method) => (
                    <button
                      type="button"
                      key={method}
                      onClick={() => setPaymentMethod(method)}
                      className={`py-2 rounded-xl text-xs font-semibold border transition ${
                        paymentMethod === method
                          ? "bg-indigo-600 text-white border-indigo-500 shadow"
                          : "bg-slate-800/60 text-slate-400 border-slate-700 hover:text-white"
                      }`}
                    >
                      {method}
                    </button>
                  ))}
                </div>
              </div>

              <div className="pt-2">
                <button
                  type="submit"
                  disabled={payLoading}
                  className="w-full py-3 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/25"
                >
                  <ShieldCheck className="w-4 h-4" />
                  {payLoading ? "Processing Atomic Payment..." : `Authorize Payment €${parseFloat(payAmount || 0).toLocaleString()}`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
