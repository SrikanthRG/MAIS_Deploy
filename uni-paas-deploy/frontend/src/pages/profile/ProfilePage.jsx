/**
 * frontend/src/pages/profile/ProfilePage.jsx
 * Comprehensive Academic & Civil Demographics User Profile Page
 * TUKE MAIS Standard: Name, Chip Card, Student/Staff ID, Birth date & place,
 * Personal ID (Rodné číslo), ID card (OP), Passport, Citizenship, Marital status,
 * Health status, Permanent address, Correspondence address, Phone, Email.
 *
 * Enforced: READ-ONLY for Students and Lecturers.
 * Modifiable ONLY by ID_ADMIN or ACADEMIC_OFFICE.
 * Also includes Self-Service Password Change for authenticated users (Students, Lecturers, etc.).
 */
import React, { useState, useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import {
  User, CreditCard, Shield, Calendar, MapPin, Mail, Phone,
  Heart, Globe, FileText, CheckCircle2, AlertTriangle, Edit3,
  Save, X, Lock, RefreshCw, KeyRound, Eye, EyeOff
} from "lucide-react";
import { apiRequest } from "../../api/client";
import { useAuth } from "../../context/AuthContext";

export default function ProfilePage() {
  const { user, role } = useAuth();
  const [searchParams] = useSearchParams();
  const targetUserId = searchParams.get("userId");

  const [profile, setProfile] = useState(null);
  const [canEdit, setCanEdit] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Edit Mode state (Admin only)
  const [isEditing, setIsEditing] = useState(false);
  const [formData, setFormData] = useState({});
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState(null);

  // Self-Service Change Password State (for all users)
  const [showPasswordModal, setShowPasswordModal] = useState(false);
  const [passwordForm, setPasswordForm] = useState({
    current_password: "",
    new_password: "",
    confirm_password: "",
  });
  const [showPasswordFields, setShowPasswordFields] = useState(false);
  const [passwordLoading, setPasswordLoading] = useState(false);
  const [passwordFeedback, setPasswordFeedback] = useState(null);

  const fetchProfile = async () => {
    setLoading(true);
    setError(null);
    try {
      const endpoint = targetUserId ? `/api/iam/profile/${targetUserId}` : "/api/iam/profile";
      const res = await apiRequest(endpoint);
      setProfile(res.profile || {});
      setCanEdit(!!res.can_edit);
      setFormData(res.profile || {});
    } catch (err) {
      setError(err.message || "Failed to load institutional profile.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProfile();
  }, [targetUserId]);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (!profile?.user_id) return;
    setSaving(true);
    setFeedback(null);
    try {
      const res = await apiRequest(`/api/iam/profile/${profile.user_id}`, {
        method: "PATCH",
        body: formData,
      });
      setFeedback({ type: "success", message: res.message || "Profile successfully updated." });
      setProfile(res.profile || formData);
      setIsEditing(false);
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to save profile changes." });
    } finally {
      setSaving(false);
    }
  };

  const handlePasswordChange = async (e) => {
    e.preventDefault();
    setPasswordFeedback(null);

    if (!passwordForm.current_password || !passwordForm.new_password) {
      setPasswordFeedback({ type: "error", message: "Please provide current and new password." });
      return;
    }

    if (passwordForm.new_password !== passwordForm.confirm_password) {
      setPasswordFeedback({ type: "error", message: "New password and confirmation password do not match." });
      return;
    }

    setPasswordLoading(true);
    try {
      const res = await apiRequest("/api/iam/auth/change-password", {
        method: "POST",
        body: {
          current_password: passwordForm.current_password,
          new_password: passwordForm.new_password,
          confirm_password: passwordForm.confirm_password,
        },
      });
      setFeedback({ type: "success", message: res.message || "Password changed successfully." });
      setShowPasswordModal(false);
      setPasswordForm({ current_password: "", new_password: "", confirm_password: "" });
    } catch (err) {
      setPasswordFeedback({ type: "error", message: err.message || "Failed to change password." });
    } finally {
      setPasswordLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Institutional Identity & Academic Record...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 bg-rose-500/10 border border-rose-500/20 rounded-2xl text-rose-300 text-sm max-w-xl mx-auto my-8 text-center">
        <AlertTriangle className="w-8 h-8 text-rose-400 mx-auto mb-2" />
        <p className="font-semibold">{error}</p>
        <button
          onClick={fetchProfile}
          className="mt-4 px-4 py-2 bg-rose-600 hover:bg-rose-500 text-white rounded-lg text-xs font-semibold transition"
        >
          Try Again
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-6xl mx-auto pb-12 animate-fadeIn">
      {/* ── HEADER ──────────────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 rounded-2xl bg-indigo-600/20 border border-indigo-500/30 flex items-center justify-center text-indigo-400 font-bold text-2xl">
            {profile?.full_name ? profile.full_name.slice(0, 2).toUpperCase() : "TU"}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-white">{profile?.full_name || "Campus User"}</h1>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-indigo-500/10 text-indigo-300 border border-indigo-500/20">
                {profile?.role || role}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Technical University of Košice &bull; Official Student & Staff Registry
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {/* Change Password button visible to everyone on their own profile */}
          {(!targetUserId || String(targetUserId) === String(user?.id)) && (
            <button
              onClick={() => {
                setShowPasswordModal(true);
                setPasswordFeedback(null);
                setPasswordForm({ current_password: "", new_password: "", confirm_password: "" });
              }}
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-indigo-300 text-xs font-semibold transition flex items-center gap-2 border border-slate-700 shadow"
            >
              <KeyRound className="w-4 h-4 text-indigo-400" />
              Change Password
            </button>
          )}

          {canEdit ? (
            !isEditing ? (
              <button
                onClick={() => setIsEditing(true)}
                className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold transition flex items-center gap-2 shadow-lg shadow-indigo-600/20"
              >
                <Edit3 className="w-4 h-4" />
                Edit Record (Admin)
              </button>
            ) : (
              <button
                onClick={() => {
                  setIsEditing(false);
                  setFormData(profile);
                }}
                className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold transition flex items-center gap-2 border border-slate-700"
              >
                <X className="w-4 h-4" />
                Cancel
              </button>
            )
          ) : (
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800/80 border border-slate-700/60 text-slate-400 text-xs font-medium">
              <Lock className="w-3.5 h-3.5 text-amber-400" />
              <span>Official Record (Read-Only)</span>
            </div>
          )}
        </div>
      </div>

      {feedback && (
        <div
          className={`p-4 rounded-xl border text-xs flex items-center justify-between ${
            feedback.type === "success"
              ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-300"
              : "bg-rose-500/10 border-rose-500/20 text-rose-300"
          }`}
        >
          <span>{feedback.message}</span>
          <button onClick={() => setFeedback(null)} className="text-slate-400 hover:text-white">&times;</button>
        </div>
      )}

      {/* ── PROFILE INFORMATION FORM / GRID ─────────────────────────────── */}
      <form onSubmit={handleSave} className="space-y-6">
        {/* Section 1: Academic & Card Credentials */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
          <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2 border-b border-slate-800 pb-3">
            <CreditCard className="w-4 h-4 text-indigo-400" />
            Academic Identifiers & Smart Cards
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Name and surname
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="full_name"
                  value={formData.full_name || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              ) : (
                <div className="text-xs font-semibold text-white bg-slate-800/40 p-2.5 rounded-xl border border-slate-800">
                  {profile.full_name || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Chip card number
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="chip_card_number"
                  value={formData.chip_card_number || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              ) : (
                <div className="text-xs font-mono text-indigo-300 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800">
                  {profile.chip_card_number || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Student number
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="student_number"
                  value={formData.student_number || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              ) : (
                <div className="text-xs font-mono text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800">
                  {profile.student_number || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Study number
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="study_number"
                  value={formData.study_number || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              ) : (
                <div className="text-xs font-mono text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800">
                  {profile.study_number || "—"}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Section 2: Civil Demographics & Official Registry */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
          <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2 border-b border-slate-800 pb-3">
            <User className="w-4 h-4 text-indigo-400" />
            Civil Demographics & National Registry
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Birth date
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="birth_date"
                  placeholder="DD.MM.YYYY"
                  value={formData.birth_date || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              ) : (
                <div className="text-xs font-mono text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800 flex items-center gap-2">
                  <Calendar className="w-3.5 h-3.5 text-slate-400" />
                  {profile.birth_date || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Place of birth
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="place_of_birth"
                  value={formData.place_of_birth || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              ) : (
                <div className="text-xs text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800 flex items-center gap-2">
                  <MapPin className="w-3.5 h-3.5 text-slate-400" />
                  {profile.place_of_birth || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Personal identification number
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="personal_id_number"
                  placeholder="YYMMDD/XXXX"
                  value={formData.personal_id_number || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              ) : (
                <div className="text-xs font-mono text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800">
                  {profile.personal_id_number || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                ID card number
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="id_card_number"
                  value={formData.id_card_number || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              ) : (
                <div className="text-xs font-mono text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800">
                  {profile.id_card_number || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Passport number
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="passport_number"
                  value={formData.passport_number || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              ) : (
                <div className="text-xs font-mono text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800">
                  {profile.passport_number || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Citizenship
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="citizenship"
                  value={formData.citizenship || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              ) : (
                <div className="text-xs text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800 flex items-center gap-2">
                  <Globe className="w-3.5 h-3.5 text-slate-400" />
                  {profile.citizenship || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Marital status
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="marital_status"
                  value={formData.marital_status || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              ) : (
                <div className="text-xs text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800">
                  {profile.marital_status || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Health status
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="health_status"
                  value={formData.health_status || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              ) : (
                <div className="text-xs text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800 flex items-center gap-2">
                  <Heart className="w-3.5 h-3.5 text-rose-400" />
                  {profile.health_status || "—"}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Section 3: Addresses & Contact Information */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
          <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2 border-b border-slate-800 pb-3">
            <MapPin className="w-4 h-4 text-indigo-400" />
            Addresses & Contact Channels
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Permanent address
              </label>
              {isEditing ? (
                <textarea
                  rows={2}
                  name="permanent_address"
                  value={formData.permanent_address || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              ) : (
                <div className="text-xs text-slate-300 bg-slate-800/40 p-3 rounded-xl border border-slate-800 leading-relaxed">
                  {profile.permanent_address || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Correspondence address
              </label>
              {isEditing ? (
                <textarea
                  rows={2}
                  name="correspondence_address"
                  value={formData.correspondence_address || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              ) : (
                <div className="text-xs text-slate-300 bg-slate-800/40 p-3 rounded-xl border border-slate-800 leading-relaxed">
                  {profile.correspondence_address || "—"}
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Phone contact
              </label>
              {isEditing ? (
                <input
                  type="text"
                  name="phone"
                  value={formData.phone || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              ) : (
                <div className="text-xs font-mono text-slate-200 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800 flex items-center gap-2">
                  <Phone className="w-3.5 h-3.5 text-slate-400" />
                  {profile.phone || "—"}
                </div>
              )}
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                Email contact
              </label>
              {isEditing ? (
                <input
                  type="email"
                  name="email"
                  value={formData.email || ""}
                  onChange={handleChange}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              ) : (
                <div className="text-xs font-mono text-indigo-400 bg-slate-800/40 p-2.5 rounded-xl border border-slate-800 flex items-center gap-2">
                  <Mail className="w-3.5 h-3.5 text-indigo-400" />
                  {profile.email || "—"}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Action Controls for Admin Editor */}
        {isEditing && (
          <div className="flex justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={() => {
                setIsEditing(false);
                setFormData(profile);
              }}
              className="px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-6 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold transition flex items-center gap-2 shadow-lg shadow-indigo-600/30"
            >
              <Save className="w-4 h-4" />
              {saving ? "Saving to Audit Log..." : "Save Record (Audit Logged)"}
            </button>
          </div>
        )}
      </form>

      {/* ── MODAL: CHANGE PASSWORD (SELF-SERVICE) ────────────────────────── */}
      {showPasswordModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setShowPasswordModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1 flex items-center gap-2">
              <KeyRound className="w-5 h-5 text-indigo-400" />
              Change Account Password
            </h3>
            <p className="text-xs text-slate-400 mb-4">
              Enter your current password and choose a new secure password (min 8 chars, 1 uppercase, 1 lowercase, 1 number, 1 special symbol).
            </p>

            {passwordFeedback && (
              <div
                className={`mb-4 p-3 rounded-xl border text-xs flex items-center gap-2 ${
                  passwordFeedback.type === "success"
                    ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-300"
                    : "bg-rose-500/10 border-rose-500/20 text-rose-300"
                }`}
              >
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>{passwordFeedback.message}</span>
              </div>
            )}

            <form onSubmit={handlePasswordChange} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Current Password *
                </label>
                <div className="relative">
                  <input
                    type={showPasswordFields ? "text" : "password"}
                    required
                    value={passwordForm.current_password}
                    onChange={(e) => setPasswordForm({ ...passwordForm, current_password: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPasswordFields(!showPasswordFields)}
                    className="absolute right-3 top-2.5 text-slate-400 hover:text-white"
                  >
                    {showPasswordFields ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  New Password *
                </label>
                <input
                  type={showPasswordFields ? "text" : "password"}
                  required
                  value={passwordForm.new_password}
                  onChange={(e) => setPasswordForm({ ...passwordForm, new_password: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Confirm New Password *
                </label>
                <input
                  type={showPasswordFields ? "text" : "password"}
                  required
                  value={passwordForm.confirm_password}
                  onChange={(e) => setPasswordForm({ ...passwordForm, confirm_password: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
                />
              </div>

              <div className="flex gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowPasswordModal(false)}
                  className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={passwordLoading}
                  className="flex-1 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow"
                >
                  <KeyRound className="w-4 h-4" />
                  {passwordLoading ? "Updating..." : "Update Password"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
