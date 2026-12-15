/**
 * frontend/src/pages/auth/LoginPage.jsx
 * Unified Login with Two-Factor TOTP Verification & External Accreditation Link.
 */
import React, { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Building2, Shield, Lock, User, ArrowRight, AlertCircle, KeyRound } from "lucide-react";
import { useAuth } from "../../context/AuthContext";

export default function LoginPage() {
  const { login, verifyMfa } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const [step, setStep] = useState(1); // 1: Credentials, 2: TOTP Challenge
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [mfaChallengeToken, setMfaChallengeToken] = useState(null);
  const [totpCode, setTotpCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const reason = searchParams.get("reason");

  const getRedirectPath = (userRole) => {
    const r = (userRole || "").toUpperCase();
    if (r === "STUDENT") return "/student/dashboard";
    if (r === "LECTURER") return "/lecturer/courses";
    if (r === "ACADEMIC_OFFICE") return "/academic-office/programs";
    if (r === "ID_ADMIN") return "/admin/users";
    return "/student/dashboard";
  };

  const handleCredentialsSubmit = async (e) => {
    e.preventDefault();
    if (!identifier.trim() || !password) {
      setError("Please provide both institutional ID and password.");
      return;
    }

    try {
      setLoading(true);
      setError(null);
      const res = await login(identifier.trim(), password);

      if (res.mfa_required) {
        setMfaChallengeToken(res.mfa_challenge_token);
        setStep(2);
      } else {
        const dest = getRedirectPath(res.role || res.user?.role);
        navigate(dest);
      }
    } catch (err) {
      setError(err.message || "Authentication failed. Please verify your credentials.");
    } finally {
      setLoading(false);
    }
  };

  const handleMfaSubmit = async (e) => {
    e.preventDefault();
    if (!totpCode || totpCode.trim().length !== 6) {
      setError("Please enter a valid 6-digit TOTP code.");
      return;
    }

    try {
      setLoading(true);
      setError(null);
      const res = await verifyMfa(mfaChallengeToken, totpCode.trim());
      const dest = getRedirectPath(res.role || res.user?.role);
      navigate(dest);
    } catch (err) {
      setError(err.message || "Invalid or expired MFA code. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col justify-center items-center bg-slate-950 p-4 selection:bg-indigo-500 selection:text-white">
      {/* Background Accent Grid */}
      <div className="absolute inset-0 bg-[radial-gradient(#1e293b_1px,transparent_1px)] [background-size:24px_24px] opacity-40 pointer-events-none" />

      <div className="w-full max-w-md relative z-10">
        {/* Institutional Branding */}
        <div className="text-center mb-8">
          <div className="w-14 h-14 bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 rounded-2xl flex items-center justify-center mx-auto mb-3 shadow-lg shadow-indigo-600/10">
            <Building2 className="w-8 h-8" />
          </div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Technical University of Košice</h1>
          <p className="text-xs uppercase tracking-widest text-indigo-400 font-semibold mt-0.5">
            TUKE • Modular Academic Information System (MAIS)
          </p>
        </div>

        {/* Card Shell */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 sm:p-8 shadow-2xl backdrop-blur-sm">
          {reason === "session_expired" && (
            <div className="mb-5 p-3 bg-amber-500/10 border border-amber-500/30 rounded-xl text-amber-300 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>Your session has expired due to inactivity. Please sign in again.</span>
            </div>
          )}

          {error && (
            <div className="mb-5 p-3.5 bg-rose-500/10 border border-rose-500/30 rounded-xl text-rose-300 text-xs flex items-center gap-2.5 animate-shake">
              <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
              <span className="leading-relaxed">{error}</span>
            </div>
          )}

          {step === 1 ? (
            <form onSubmit={handleCredentialsSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Institutional ID or Email
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-500 absolute left-3.5 top-3.5" />
                  <input
                    type="text"
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    placeholder="e.g. 23INF001 or staff@tuke.sk"
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white placeholder-slate-600 focus:outline-none focus:border-indigo-500 transition"
                    autoFocus
                    required
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-3.5" />
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white placeholder-slate-600 focus:outline-none focus:border-indigo-500 transition"
                    required
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full mt-2 py-3 px-4 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-sm font-semibold transition flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/25 disabled:opacity-50"
              >
                {loading ? (
                  <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                ) : (
                  <>
                    <span>Sign In to Portal</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>
          ) : (
            <form onSubmit={handleMfaSubmit} className="space-y-4">
              <div className="text-center mb-3">
                <div className="w-10 h-10 rounded-full bg-indigo-500/10 text-indigo-400 flex items-center justify-center mx-auto mb-2">
                  <KeyRound className="w-5 h-5" />
                </div>
                <h3 className="text-base font-semibold text-white">Two-Factor Authentication</h3>
                <p className="text-xs text-slate-400 mt-1">
                  Enter the 6-digit TOTP code generated by your authenticator app
                </p>
              </div>

              <div>
                <input
                  type="text"
                  maxLength={6}
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ""))}
                  placeholder="000000"
                  className="w-full text-center tracking-[0.4em] text-2xl font-mono py-3 bg-slate-950 border border-slate-700 rounded-xl text-white focus:outline-none focus:border-indigo-500"
                  autoFocus
                  required
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setStep(1);
                    setTotpCode("");
                    setError(null);
                  }}
                  className="w-1/3 py-2.5 px-3 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
                >
                  Back
                </button>
                <button
                  type="submit"
                  disabled={loading || totpCode.length !== 6}
                  className="flex-1 py-2.5 px-4 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  {loading ? "Verifying..." : "Verify & Continue"}
                </button>
              </div>
            </form>
          )}

          {/* Public Campus Directory & External Verification Card */}
          <div className="mt-6 pt-5 border-t border-slate-800 space-y-3">
            <Link
              to="/directory/programs"
              className="w-full py-2.5 px-4 rounded-xl bg-slate-800/80 hover:bg-slate-800 border border-indigo-500/30 hover:border-indigo-400/60 text-indigo-300 hover:text-white text-xs font-semibold transition flex items-center justify-between gap-2"
            >
              <span className="inline-flex items-center gap-2">
                <Building2 className="w-4 h-4 text-indigo-400 shrink-0" />
                <span>Browse Public Campus Directory (No Login Required)</span>
              </span>
              <ArrowRight className="w-3.5 h-3.5 shrink-0" />
            </Link>

            <div className="flex flex-wrap items-center justify-center gap-1.5">
              <Link
                to="/directory/programs"
                className="px-2.5 py-1 rounded-full bg-slate-950/80 border border-slate-800 hover:border-indigo-500/40 text-[11px] font-medium text-slate-300 hover:text-indigo-300 transition"
              >
                Study Programmes
              </Link>
              <Link
                to="/directory/courses"
                className="px-2.5 py-1 rounded-full bg-slate-950/80 border border-slate-800 hover:border-indigo-500/40 text-[11px] font-medium text-slate-300 hover:text-indigo-300 transition"
              >
                Courses
              </Link>
              <Link
                to="/directory/rooms"
                className="px-2.5 py-1 rounded-full bg-slate-950/80 border border-slate-800 hover:border-indigo-500/40 text-[11px] font-medium text-slate-300 hover:text-indigo-300 transition"
              >
                Rooms &amp; Labs
              </Link>
              <Link
                to="/directory/timetables"
                className="px-2.5 py-1 rounded-full bg-slate-950/80 border border-slate-800 hover:border-indigo-500/40 text-[11px] font-medium text-slate-300 hover:text-indigo-300 transition"
              >
                Timetables
              </Link>
              <Link
                to="/directory/calendar"
                className="px-2.5 py-1 rounded-full bg-slate-950/80 border border-slate-800 hover:border-indigo-500/40 text-[11px] font-medium text-slate-300 hover:text-indigo-300 transition"
              >
                School Calendar
              </Link>
            </div>

            <div className="text-center pt-1">
              <Link
                to="/verify"
                className="text-xs font-medium text-slate-400 hover:text-indigo-400 transition inline-flex items-center gap-1.5"
              >
                <span>External Employer / University? Verify a Degree</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
        </div>

        {/* Security Notice */}
        <p className="text-center text-[11px] text-slate-500 mt-6 flex items-center justify-center gap-1.5">
          <Shield className="w-3.5 h-3.5" />
          <span>Secured with Fernet PII Encryption & SHA-256 Audit Trail</span>
        </p>
      </div>
    </div>
  );
}
