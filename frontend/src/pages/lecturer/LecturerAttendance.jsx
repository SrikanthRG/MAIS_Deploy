/**
 * frontend/src/pages/lecturer/LecturerAttendance.jsx
 * Lecturer Portal - Tab 2: Attendance
 * Features: Hour-wise attendance recording, bulk toggles, 423 lock state banner,
 * and live 75% attendance defaulter tracking.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  CalendarCheck, Clock, Lock, CheckCircle2, XCircle, AlertTriangle,
  Users, Save, Filter, RefreshCw
} from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function LecturerAttendance() {
  const [courses, setCourses] = useState([]);
  const [selectedAllocId, setSelectedAllocId] = useState("");
  const [sessionDate, setSessionDate] = useState(() => new Date().toISOString().split("T")[0]);
  const [hourSlot, setHourSlot] = useState(1);

  // Attendance Session Data
  const [attendanceData, setAttendanceData] = useState(null);
  const [records, setRecords] = useState([]); // [{ student_id, roll_number, full_name, status }]
  const [isLocked, setIsLocked] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState(null);

  // Defaulters
  const [defaulters, setDefaulters] = useState([]);
  const [defaultersLoading, setDefaultersLoading] = useState(false);
  const [showDefaulters, setShowDefaulters] = useState(false);

  // Initial courses load
  useEffect(() => {
    async function initCourses() {
      try {
        const res = await apiRequest("/api/academics/lecturer/courses");
        const list = Array.isArray(res) ? res : (res?.allocations || res?.courses || []);
        setCourses(list);
        if (list.length > 0) {
          setSelectedAllocId(String(list[0].allocation_id || list[0].id));
        }
      } catch (err) {
        setFeedback({ type: "error", message: err.message || "Failed to load courses." });
      }
    }
    initCourses();
  }, []);

  // Fetch Attendance Session
  const loadAttendance = useCallback(async () => {
    if (!selectedAllocId) return;
    setLoading(true);
    setFeedback(null);
    try {
      const res = await apiRequest(
        `/api/academics/lecturer/attendance/${selectedAllocId}?session_date=${sessionDate}&hour_slot=${hourSlot}`
      );
      setAttendanceData(res);
      setIsLocked(res?.is_locked || false);
      setRecords(
        (res?.students || []).map((s) => ({
          student_id: s.student_id,
          roll_number: s.roll_number,
          full_name: s.full_name,
          status: s.status || "PRESENT",
        }))
      );
    } catch (err) {
      if (err.status === 423) {
        setIsLocked(true);
        setFeedback({
          type: "error",
          message: err.message || "Attendance session is permanently locked.",
        });
      } else {
        setFeedback({
          type: "error",
          message: err.message || "Failed to fetch attendance for this slot.",
        });
      }
    } finally {
      setLoading(false);
    }
  }, [selectedAllocId, sessionDate, hourSlot]);

  useEffect(() => {
    loadAttendance();
  }, [loadAttendance]);

  // Load Defaulters
  const loadDefaulters = async () => {
    if (!selectedAllocId) return;
    setDefaultersLoading(true);
    try {
      const res = await apiRequest(`/api/academics/lecturer/attendance/${selectedAllocId}/defaulters?threshold=75`);
      setDefaulters(res?.defaulters || []);
      setShowDefaulters(true);
    } catch (err) {
      alert(err.message || "Failed to load defaulters.");
    } finally {
      setDefaultersLoading(false);
    }
  };

  const handleStatusChange = (studentId, newStatus) => {
    if (isLocked) return;
    setRecords((prev) =>
      prev.map((r) => (r.student_id === studentId ? { ...r, status: newStatus } : r))
    );
  };

  const setAllStatus = (newStatus) => {
    if (isLocked) return;
    setRecords((prev) => prev.map((r) => ({ ...r, status: newStatus })));
  };

  const handleSaveAttendance = async () => {
    if (!selectedAllocId || isLocked) return;
    setSaving(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/academics/lecturer/attendance/${selectedAllocId}`, {
        method: "POST",
        body: {
          session_date: sessionDate,
          hour_slot: parseInt(hourSlot, 10),
          records: records.map((r) => ({
            student_id: r.student_id,
            status: r.status,
          })),
        },
      });
      setFeedback({
        type: "success",
        message: `Attendance for Hour ${hourSlot} (${sessionDate}) recorded successfully!`,
      });
      await loadAttendance();
    } catch (err) {
      if (err.status === 423) {
        setIsLocked(true);
      }
      setFeedback({
        type: "error",
        message: err.message || "Failed to save attendance.",
      });
    } finally {
      setSaving(false);
    }
  };

  const selectedCourse = courses.find((c) => String(c.allocation_id) === String(selectedAllocId));

  return (
    <div className="space-y-6">
      {/* ── HEADER & CONTROLS ───────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <CalendarCheck className="w-5 h-5 text-indigo-400" />
              Hour-Wise Attendance Register
            </h1>
            <p className="text-xs text-slate-400 mt-0.5">
              Record daily lecture presence, observe lock deadlines, and monitor defaulters below 75%.
            </p>
          </div>

          <button
            onClick={loadDefaulters}
            disabled={defaultersLoading || !selectedAllocId}
            className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-rose-300 border border-slate-700 rounded-xl text-xs font-semibold transition flex items-center gap-1.5 self-start sm:self-auto"
          >
            <AlertTriangle className="w-4 h-4 text-rose-400" />
            {defaultersLoading ? "Calculating..." : "View Defaulters (< 75%)"}
          </button>
        </div>

        {/* Filters Bar */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
          {/* Course Selector */}
          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
              Assigned Course / Section *
            </label>
            <select
              value={selectedAllocId}
              onChange={(e) => setSelectedAllocId(e.target.value)}
              className="w-full bg-slate-800/80 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              {courses.map((c) => {
                const allocId = c.allocation_id || c.id;
                const room = c.room_number || (typeof c.room === "string" ? c.room : c.room?.room_number) || "";
                return (
                  <option key={allocId} value={allocId}>
                    {c.course_code} — {c.course_title} (Sec {c.section || "A"}{room ? ` • Room ${room}` : ""})
                  </option>
                );
              })}
            </select>
          </div>

          {/* Session Date */}
          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
              Session Date *
            </label>
            <input
              type="date"
              value={sessionDate}
              onChange={(e) => setSessionDate(e.target.value)}
              className="w-full bg-slate-800/80 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
            />
          </div>

          {/* Hour Slot */}
          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
              Class Hour Slot *
            </label>
            <select
              value={hourSlot}
              onChange={(e) => setHourSlot(Number(e.target.value))}
              className="w-full bg-slate-800/80 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
            >
              {[1, 2, 3, 4, 5, 6].map((h) => (
                <option key={h} value={h}>
                  Hour {h} (0{h + 8}:00 - 0{h + 9}:00)
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* ── 423 LOCK STATE BANNER ────────────────────────────────────────── */}
      {isLocked && (
        <div className="bg-rose-500/10 border-2 border-rose-500/40 rounded-2xl p-5 shadow-lg flex items-start gap-4 animate-fadeIn">
          <div className="w-10 h-10 rounded-xl bg-rose-500/20 text-rose-400 border border-rose-500/30 flex items-center justify-center shrink-0">
            <Lock className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-rose-300 tracking-wide uppercase">
              Session Locked by Institutional Policy (HTTP 423)
            </h3>
            <p className="text-xs text-rose-200/90 mt-1 leading-relaxed">
              Attendance records for this date and hour have passed the permitted edit window and are permanently locked.
              Further modifications require an administrative exception override from the <strong>Academic Office</strong>.
            </p>
          </div>
        </div>
      )}

      {/* ── FEEDBACK NOTIFICATIONS ───────────────────────────────────────── */}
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

      {/* ── ATTENDANCE MARKING GRID ──────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
        <div className="p-5 border-b border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-sm font-bold text-white uppercase tracking-wider">
              Student Register &bull; {selectedCourse?.course_code || "Course"} (Hour {hourSlot})
            </h2>
            <p className="text-xs text-slate-400">Total Enrolled: {records.length} students</p>
          </div>

          {!isLocked && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setAllStatus("PRESENT")}
                className="px-3 py-1.5 rounded-lg bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 text-xs font-semibold transition"
              >
                Mark All Present
              </button>
              <button
                type="button"
                onClick={() => setAllStatus("ABSENT")}
                className="px-3 py-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30 text-xs font-semibold transition"
              >
                Mark All Absent
              </button>
            </div>
          )}
        </div>

        {loading ? (
          <div className="py-20 text-center text-slate-400 flex flex-col items-center">
            <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-2" />
            <span className="text-xs">Loading Session Roster...</span>
          </div>
        ) : records.length === 0 ? (
          <div className="py-12 text-center text-slate-500 text-xs italic">
            No enrolled students in this course section.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Roll Number</th>
                  <th className="py-3 px-4 font-semibold">Student Name</th>
                  <th className="py-3 px-4 font-semibold text-center">Status Toggle</th>
                  <th className="py-3 px-4 font-semibold text-right">Selected Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {records.map((r, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-4 font-mono font-bold text-indigo-400">
                      {r.roll_number}
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-200">
                      {r.full_name}
                    </td>
                    <td className="py-3 px-4 text-center">
                      <div className="inline-flex rounded-xl p-1 bg-slate-800/80 border border-slate-700/60 gap-1">
                        {["PRESENT", "ABSENT", "EXCUSED"].map((st) => (
                          <button
                            key={st}
                            type="button"
                            disabled={isLocked}
                            onClick={() => handleStatusChange(r.student_id, st)}
                            className={`px-3 py-1 rounded-lg text-xs font-bold transition disabled:opacity-50 ${
                              r.status === st
                                ? st === "PRESENT"
                                  ? "bg-emerald-600 text-white shadow"
                                  : st === "ABSENT"
                                  ? "bg-rose-600 text-white shadow"
                                  : "bg-amber-600 text-white shadow"
                                : "text-slate-400 hover:text-white"
                            }`}
                          >
                            {st}
                          </button>
                        ))}
                      </div>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <StatusBadge status={r.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {!isLocked && records.length > 0 && (
          <div className="p-4 bg-slate-800/40 border-t border-slate-800 flex justify-end">
            <button
              onClick={handleSaveAttendance}
              disabled={saving}
              className="px-6 py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition flex items-center gap-2 shadow-lg shadow-indigo-600/25"
            >
              <Save className="w-4 h-4" />
              {saving ? "Saving Register..." : "Save Session Attendance"}
            </button>
          </div>
        )}
      </div>

      {/* ── 75% DEFAULTERS LIST DRAWER ───────────────────────────────────── */}
      {showDefaulters && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-rose-400" />
              <h2 className="text-sm font-bold text-white uppercase tracking-wider">
                Attendance Defaulters (&lt; 75% in {selectedCourse?.course_code})
              </h2>
            </div>
            <button
              onClick={() => setShowDefaulters(false)}
              className="text-xs text-slate-400 hover:text-white"
            >
              Close
            </button>
          </div>

          {defaulters.length === 0 ? (
            <p className="text-xs text-emerald-400 italic py-2">
              All students are in good standing (&gt;= 75.0% attendance)!
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-800/40 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                    <th className="py-2.5 px-3 font-semibold">Roll No</th>
                    <th className="py-2.5 px-3 font-semibold">Student Name</th>
                    <th className="py-2.5 px-3 font-semibold text-center">Conducted / Attended</th>
                    <th className="py-2.5 px-3 font-semibold text-right">Attendance %</th>
                    <th className="py-2.5 px-3 font-semibold text-right">Classes Needed</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {defaulters.map((d, dIdx) => (
                    <tr key={dIdx} className="hover:bg-slate-800/30 transition">
                      <td className="py-2.5 px-3 font-mono font-bold text-rose-400">{d.roll_number}</td>
                      <td className="py-2.5 px-3 text-slate-200">{d.full_name}</td>
                      <td className="py-2.5 px-3 text-center text-slate-400">
                        {d.conducted} / {d.attended}
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <StatusBadge status={d.percentage} type="attendance" />
                      </td>
                      <td className="py-2.5 px-3 text-right text-rose-300 font-bold">
                        +{d.classes_needed_for_75} sessions
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
