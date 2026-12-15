/**
 * frontend/src/components/MfaSetupModal.jsx
 * Modal for two-factor authentication (TOTP) enrollment.
 */
import React, { useState } from "react";
import { Shield, X, Check, Copy, AlertCircle } from "lucide-react";
import { useAuth } from "../context/AuthContext";

export default function MfaSetupModal({ isOpen, onClose }) {
  const { user, setupMfa, confirmMfa } = useAuth();
  const [step, setStep] = useState(1); // 1: Setup display, 2: Code verification, 3: Success
  const [mfaData, setMfaData] = useState(null);
  const [totpCode, setTotpCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(false);

  if (!isOpen) return null;

  const handleStartSetup = async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await setupMfa();
      setMfaData(res);
      setStep(2);
    } catch (err) {
      setError(err.message || "Failed to initiate MFA setup.");
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyCode = async (e) => {
    e.preventDefault();
    if (!totpCode || totpCode.trim().length !== 6) {
      setError("Please enter a valid 6-digit TOTP verification code.");
      return;
    }

    try {
      setLoading(true);
      setError(null);
      await confirmMfa(totpCode.trim());
      setStep(3);
    } catch (err) {
      setError(err.message || "Invalid verification code. Please check your authenticator app.");
    } finally {
      setLoading(false);
    }
  };

  const copySecret = () => {
    if (mfaData?.mfa_secret) {
      navigator.clipboard.writeText(mfaData.mfa_secret);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-md p-6 shadow-2xl relative text-slate-100">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-slate-400 hover:text-slate-200 transition"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="flex items-center gap-3 mb-6">
          <div className="w-10 h-10 rounded-xl bg-indigo-500/10 text-indigo-400 flex items-center justify-center">
            <Shield className="w-6 h-6" />
          </div>
          <div>
            <h3 className="text-lg font-bold text-white">Security & TOTP MFA</h3>
            <p className="text-xs text-slate-400">Two-Factor Authenticator Enrollment</p>
          </div>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-500/10 border border-red-500/30 rounded-xl text-red-400 text-xs flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {step === 1 && (
          <div className="space-y-4">
            <p className="text-sm text-slate-300">
              Enhance your institutional portal security using Google Authenticator, Microsoft Authenticator, or 1Password.
            </p>
            <div className="p-4 bg-slate-800/60 rounded-xl border border-slate-700/60 space-y-2 text-xs text-slate-300">
              <div className="flex justify-between">
                <span className="text-slate-400">Current Status:</span>
                <span className={user?.mfa_enabled ? "text-emerald-400 font-semibold" : "text-amber-400 font-semibold"}>
                  {user?.mfa_enabled ? "ENABLED" : "NOT CONFIGURED"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Account Role:</span>
                <span className="text-indigo-400 font-semibold">{user?.role || "USER"}</span>
              </div>
            </div>

            <button
              onClick={handleStartSetup}
              disabled={loading}
              className="w-full py-2.5 px-4 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-sm font-semibold transition disabled:opacity-50"
            >
              {loading ? "Initializing..." : user?.mfa_enabled ? "Re-configure Authenticator" : "Begin MFA Setup"}
            </button>
          </div>
        )}

        {step === 2 && (
          <form onSubmit={handleVerifyCode} className="space-y-4">
            <p className="text-xs text-slate-300">
              1. Add the secret key below into your authenticator app (or scan the key code):
            </p>

            <div className="p-3 bg-slate-800 rounded-xl border border-slate-700 flex items-center justify-between">
              <span className="font-mono text-xs tracking-wider text-indigo-300 select-all">
                {mfaData?.mfa_secret || "JBSWY3DPEHPK3PXP..."}
              </span>
              <button
                type="button"
                onClick={copySecret}
                className="text-slate-400 hover:text-white p-1 rounded transition"
                title="Copy Secret"
              >
                {copied ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4" />}
              </button>
            </div>

            <p className="text-xs text-slate-300">
              2. Enter the current 6-digit code shown in your app to activate:
            </p>

            <input
              type="text"
              maxLength={6}
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ""))}
              placeholder="000000"
              className="w-full text-center tracking-widest text-2xl font-mono py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white focus:outline-none focus:border-indigo-500"
            />

            <button
              type="submit"
              disabled={loading || totpCode.length !== 6}
              className="w-full py-2.5 px-4 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-sm font-semibold transition disabled:opacity-50"
            >
              {loading ? "Verifying..." : "Verify & Activate MFA"}
            </button>
          </form>
        )}

        {step === 3 && (
          <div className="text-center py-4 space-y-4">
            <div className="w-12 h-12 bg-emerald-500/10 text-emerald-400 rounded-full flex items-center justify-center mx-auto">
              <Check className="w-6 h-6" />
            </div>
            <h4 className="text-lg font-bold text-white">MFA Enrollment Complete</h4>
            <p className="text-xs text-slate-300">
              Two-factor authentication is now active on your account. You will be prompted for a TOTP code during future logins.
            </p>
            <button
              onClick={onClose}
              className="w-full py-2.5 px-4 bg-slate-800 hover:bg-slate-700 text-white rounded-xl text-sm font-semibold transition"
            >
              Done
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
