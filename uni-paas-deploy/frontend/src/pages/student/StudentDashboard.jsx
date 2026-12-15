/**
 * frontend/src/pages/student/StudentDashboard.jsx
 * Student Portal - Tab 1: Dashboard
 * Features: Student profile card, live attendance progress with <75% defaulter alert,
 * master timetable schedule, and institutional notices.
 */
import React, { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import {
  Calendar, Clock, AlertTriangle, CheckCircle, Bell,
  BookOpen, User, Building, MapPin, RefreshCw, ExternalLink
} from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

const DAYS_OF_WEEK = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY"];

export default function StudentDashboard() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);
  const [selectedDay, setSelectedDay] = useState(() => {
    const dayIndex = new Date().getDay(); // 0 is Sun, 1 is Mon...
    return dayIndex >= 1 && dayIndex <= 6 ? DAYS_OF_WEEK[dayIndex - 1] : "MONDAY";
  });

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    setIsMaintenance(false);
    try {
      const res = await apiRequest("/api/academics/student/dashboard");
      setData(res);
    } catch (err) {
      if (err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setError(err.message || "Failed to load dashboard data.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    const refresh = () => loadDashboard();
    const onStorage = (e) => {
      if (e.key === "mais:enrollment-changed") refresh();
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") refresh();
    };
    window.addEventListener("mais:enrollment-changed", refresh);
    window.addEventListener("focus", refresh);
    window.addEventListener("storage", onStorage);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("mais:enrollment-changed", refresh);
      window.removeEventListener("focus", refresh);
      window.removeEventListener("storage", onStorage);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [loadDashboard]);

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Student Dashboard...</p>
      </div>
    );
  }

  if (isMaintenance) {
    return <ModuleUnavailable module="Academics" onRetry={loadDashboard} />;
  }

  if (error) {
    return (
      <div className="p-6 bg-rose-500/10 border border-rose-500/20 rounded-2xl text-rose-300 text-sm max-w-xl mx-auto my-8 text-center">
        <AlertTriangle className="w-8 h-8 text-rose-400 mx-auto mb-2" />
        <p className="font-semibold">{error}</p>
        <button
          onClick={loadDashboard}
          className="mt-4 px-4 py-2 bg-rose-600 hover:bg-rose-500 text-white rounded-lg text-xs font-semibold transition"
        >
          Try Again
        </button>
      </div>
    );
  }

  const { student, active_semester, overall_attendance, subject_attendance = [], timetable = [], notices = [] } = data || {};
  const isDefaulter = overall_attendance?.below_threshold || (overall_attendance?.percentage < 75.0);

  // Filter timetable slots by selected day (tolerant to MON/MONDAY format)
  const DAY_ALIASES = {
    MONDAY: ["MON", "MONDAY"],
    TUESDAY: ["TUE", "TUESDAY"],
    WEDNESDAY: ["WED", "WEDNESDAY"],
    THURSDAY: ["THU", "THURSDAY"],
    FRIDAY: ["FRI", "FRIDAY"],
    SATURDAY: ["SAT", "SATURDAY"],
  };

  const filteredSlots = timetable
    .filter((slot) => {
      const raw = (slot.day_of_week || "").toUpperCase();
      const valid = DAY_ALIASES[selectedDay] || [selectedDay];
      return valid.includes(raw);
    })
    .sort((a, b) => (a.start_time || "").localeCompare(b.start_time || "") || (a.hour_slot || 0) - (b.hour_slot || 0));

  return (
    <div className="space-y-6">
      {/* ── 1. STUDENT PROFILE HEADER ────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 rounded-2xl bg-indigo-600/20 border border-indigo-500/30 flex items-center justify-center text-indigo-400 font-bold text-xl">
            {student?.full_name ? student.full_name.slice(0, 2).toUpperCase() : "ST"}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-white">{student?.full_name || "Student"}</h1>
              <span className="font-mono text-xs px-2.5 py-0.5 rounded-full bg-slate-800 text-indigo-300 border border-slate-700">
                {student?.roll_number}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-1 flex flex-wrap items-center gap-3">
              <span className="flex items-center gap-1"><Building className="w-3.5 h-3.5" /> Department ID: {student?.department_id}</span>
              <span>&bull;</span>
              <span>Batch {student?.batch_year || "2023–2027"}</span>
              <span>&bull;</span>
              <span className="text-slate-300 font-medium">{active_semester?.code || "Current Semester"}</span>
            </p>
            <div className="mt-2.5">
              <Link
                to="/student/profile"
                className="inline-flex items-center gap-1.5 px-3 py-1 bg-indigo-600/20 hover:bg-indigo-600/30 text-indigo-300 border border-indigo-500/30 rounded-lg text-xs font-semibold transition"
              >
                <User className="w-3.5 h-3.5" />
                <span>View Full Official Profile</span>
                <ExternalLink className="w-3 h-3 opacity-70" />
              </Link>
            </div>
          </div>
        </div>

        {/* Overall Attendance Summary Pill */}
        <div className="flex items-center gap-4 bg-slate-800/60 border border-slate-700/60 p-4 rounded-xl">
          <div>
            <p className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">Overall Attendance</p>
            <div className="flex items-baseline gap-2 mt-0.5">
              <span className={`text-2xl font-black ${isDefaulter ? "text-rose-400" : "text-emerald-400"}`}>
                {overall_attendance?.percentage ?? 100}%
              </span>
              <span className="text-xs text-slate-400">
                ({overall_attendance?.total_attended || 0}/{overall_attendance?.total_conducted || 0} hrs)
              </span>
            </div>
          </div>
          <StatusBadge status={overall_attendance?.percentage} type="attendance" />
        </div>
      </div>

      {/* ── 2. CRITICAL DEFAULTER WARNING BANNER (< 75%) ─────────────────── */}
      {isDefaulter && (
        <div className="bg-rose-500/10 border-2 border-rose-500/40 rounded-2xl p-5 shadow-lg flex items-start gap-4 animate-fadeIn">
          <div className="w-10 h-10 rounded-xl bg-rose-500/20 text-rose-400 border border-rose-500/30 flex items-center justify-center shrink-0">
            <AlertTriangle className="w-6 h-6 animate-pulse" />
          </div>
          <div className="flex-1">
            <h3 className="text-sm font-bold text-rose-300 tracking-wide uppercase">
              Critical Attendance Defaulter Alert (&lt; 75% Requirement)
            </h3>
            <p className="text-xs text-rose-200/90 mt-1 leading-relaxed">
              Your overall attendance is currently at <strong>{overall_attendance?.percentage}%</strong>, which is below the Autonomous College mandatory minimum of <strong>75.0%</strong>.
              Failure to make up missed sessions will result in automated debarment from semester-end examinations and hall ticket forfeiture.
            </p>
            {overall_attendance?.classes_needed_for_threshold > 0 && (
              <p className="text-xs font-semibold text-rose-300 mt-2">
                &rarr; You must attend at least <strong>{overall_attendance.classes_needed_for_threshold} consecutive upcoming sessions</strong> without absence to restore 75.0% standing.
              </p>
            )}
          </div>
        </div>
      )}

      {/* ── 3. ATTENDANCE BREAKDOWN BY SUBJECT ────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2">
          <BookOpen className="w-4 h-4 text-indigo-400" />
          Course Attendance Breakdown
        </h2>

        {subject_attendance.length === 0 ? (
          <p className="text-xs text-slate-500 italic">No course attendance records found for this semester.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {subject_attendance.map((sub, idx) => (
              <div
                key={idx}
                className={`p-4 rounded-xl border transition ${
                  sub.below_threshold
                    ? "bg-rose-500/5 border-rose-500/30"
                    : "bg-slate-800/40 border-slate-800 hover:border-slate-700"
                }`}
              >
                <div className="flex items-start justify-between gap-2 mb-2">
                  <div>
                    <span className="font-mono text-[10px] font-bold text-indigo-400 uppercase">{sub.course_code}</span>
                    <h4 className="text-xs font-semibold text-white line-clamp-1">{sub.course_title}</h4>
                  </div>
                  <StatusBadge status={sub.percentage} type="attendance" />
                </div>

                <div className="w-full bg-slate-800 rounded-full h-1.5 overflow-hidden my-2">
                  <div
                    className={`h-full rounded-full ${sub.below_threshold ? "bg-rose-500" : "bg-emerald-500"}`}
                    style={{ width: `${Math.min(100, sub.percentage)}%` }}
                  />
                </div>

                <div className="flex items-center justify-between text-[11px] text-slate-400 mt-1">
                  <span>Attended: {sub.classes_attended}/{sub.classes_conducted}</span>
                  {sub.below_threshold && (
                    <span className="text-rose-400 font-medium">Needs +{sub.classes_needed_for_threshold} hrs</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ── 4. MASTER TIMETABLE SCHEDULE ─────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
          <div>
            <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <Calendar className="w-4 h-4 text-indigo-400" />
              Class Timetable Schedule
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">View your weekly lecture and laboratory slots</p>
          </div>

          {/* Day Selector Pills */}
          <div className="flex flex-wrap gap-1.5 bg-slate-800/70 p-1.5 rounded-xl border border-slate-700/60">
            {DAYS_OF_WEEK.map((day) => (
              <button
                key={day}
                onClick={() => setSelectedDay(day)}
                className={`px-3 py-1 rounded-lg text-xs font-semibold transition ${
                  selectedDay === day
                    ? "bg-indigo-600 text-white shadow-md shadow-indigo-600/30"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                {day.slice(0, 3)}
              </button>
            ))}
          </div>
        </div>

        {filteredSlots.length === 0 ? (
          <div className="py-12 text-center text-slate-500 border border-dashed border-slate-800 rounded-xl">
            <Clock className="w-8 h-8 mx-auto mb-2 opacity-50" />
            <p className="text-xs">No scheduled lectures for {selectedDay}.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {filteredSlots.map((slot, idx) => (
              <div
                key={idx}
                className="bg-slate-800/50 border border-slate-800 rounded-xl p-4 flex flex-col justify-between hover:border-slate-700 transition"
              >
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-indigo-500/10 text-indigo-300 border border-indigo-500/20">
                      Hour {slot.hour_slot}
                    </span>
                    <span className="text-[11px] text-slate-400 flex items-center gap-1">
                      <Clock className="w-3 h-3 text-slate-500" />
                      {slot.start_time || `0${slot.hour_slot + 8}:00`} &ndash; {slot.end_time || `0${slot.hour_slot + 9}:00`}
                    </span>
                  </div>
                  <h4 className="text-sm font-semibold text-white line-clamp-1">{slot.course_title || "Course Title"}</h4>
                  <p className="font-mono text-xs text-indigo-400 mt-0.5">{slot.course_code}</p>
                </div>

                <div className="pt-3 mt-3 border-t border-slate-800/80 flex items-center justify-between text-xs text-slate-400">
                  <span className="flex items-center gap-1">
                    <MapPin className="w-3.5 h-3.5 text-slate-500" />
                    {slot.classroom || "Lecture Hall"}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ── 5. COLLEGE NOTICES & CIRCULARS ───────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2">
          <Bell className="w-4 h-4 text-indigo-400" />
          Autonomous College Notices & Circulars
        </h2>

        {notices.length === 0 ? (
          <p className="text-xs text-slate-500 italic">No active circulars at this time.</p>
        ) : (
          <div className="divide-y divide-slate-800">
            {notices.map((n, idx) => (
              <div key={idx} className="py-4 first:pt-0 last:pb-0">
                <div className="flex items-center gap-2 mb-1">
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                    n.priority === "HIGH" || n.priority === "URGENT"
                      ? "bg-rose-500/20 text-rose-300 border border-rose-500/30"
                      : "bg-indigo-500/10 text-indigo-300 border border-indigo-500/20"
                  }`}>
                    {n.priority || (n.department_code && n.department_code !== "ALL" ? n.department_code : "GENERAL")}
                  </span>
                  <span className="text-xs font-semibold text-white">{n.title}</span>
                  <span className="text-[10px] text-slate-500 ml-auto">
                    {new Date(n.created_at).toLocaleDateString()}
                  </span>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed mt-1">{n.body || n.content}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
