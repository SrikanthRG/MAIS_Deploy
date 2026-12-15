/**
 * frontend/src/pages/portal/TimetablesPage.jsx
 * TUKE MAIS Timetable Browser with 4 Modes (Student, Room, Teacher, Course)
 * and 2 Views (Weekly Time Grid & Monthly Calendar View).
 * Includes iCal Export (.ics) and Browser Print.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  Calendar, Clock, User, BookOpen, Building2, Download, Printer,
  Search, Filter, ChevronLeft, ChevronRight, Layers, AlertCircle
} from "lucide-react";
import { apiRequest } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import TukeWeeklyTimetable from "../../components/TukeWeeklyTimetable";

const FACULTIES = [
  { code: "FEI", name: "Faculty of Electrical Engineering & Informatics" },
  { code: "FBERG", name: "Faculty of Mining, Ecology & Geotechnology" },
  { code: "SjF", name: "Faculty of Mechanical Engineering" },
  { code: "StF", name: "Faculty of Civil Engineering" },
  { code: "EkF", name: "Faculty of Economics" },
];

export default function TimetablesPage() {
  const { user, role, isAuthenticated } = useAuth();
  const [mode, setMode] = useState(isAuthenticated ? "student" : "course");
  const [view, setView] = useState("week"); // week, calendar
  const [identifier, setIdentifier] = useState("");
  const [faculty, setFaculty] = useState("");
  const [period, setPeriod] = useState("2026-WT");
  const [studyGroup, setStudyGroup] = useState("1-INF-A");
  const [roomsList, setRoomsList] = useState([]);
  const [coursesList, setCoursesList] = useState([]);
  const [semestersList, setSemestersList] = useState([]);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [slots, setSlots] = useState([]);
  const [exams, setExams] = useState([]);

  // Fetch rooms, courses, and semesters catalog
  useEffect(() => {
    apiRequest("/api/academics/public/rooms", { skipAuthRedirect: true })
      .then((res) => setRoomsList(res.rooms || []))
      .catch(() => {});
    apiRequest("/api/academics/public/courses", { skipAuthRedirect: true })
      .then((res) => setCoursesList(res.courses || []))
      .catch(() => {});
    apiRequest("/api/academics/public/semesters", { skipAuthRedirect: true })
      .then((res) => {
        const list = res.semesters || [];
        setSemestersList(list);
        const active = list.find((s) => s.is_active) || list[0];
        if (active) setPeriod(active.code);
      })
      .catch(() => {});
  }, []);

  // Default identifier on initial mount
  useEffect(() => {
    if (!isAuthenticated) {
      if (mode === "student") setMode("course");
      return;
    }
    if (role === "STUDENT" && user?.roll_number) {
      setMode("student");
      setIdentifier(user.roll_number);
    } else if (role === "LECTURER" && user?.staff_code) {
      setMode("teacher");
      setIdentifier(user.staff_code);
    }
  }, [user, role, isAuthenticated]);

  const fetchTimetable = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const effectiveMode = !isAuthenticated && mode === "student" ? "course" : mode;
      const q = new URLSearchParams({
        mode: effectiveMode,
        identifier: identifier || "",
        view,
        period: period || "",
        faculty: faculty || "",
      });
      const basePath = isAuthenticated
        ? "/api/academics/portal/timetable"
        : "/api/academics/public/timetable";
      const res = await apiRequest(`${basePath}?${q.toString()}`, { skipAuthRedirect: true });
      setSlots(res.slots || []);
      setExams(res.exams || []);
    } catch (err) {
      setError(err.message || "Failed to load timetable.");
    } finally {
      setLoading(false);
    }
  }, [mode, view, isAuthenticated, identifier, period, faculty]);

  useEffect(() => {
    fetchTimetable();
  }, [fetchTimetable]);

  useEffect(() => {
    const refresh = () => fetchTimetable();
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
  }, [fetchTimetable]);

  const selectedSem = semestersList.find((s) => s.code === period);
  const computedWeekStart = (() => {
    const startStr = selectedSem?.start_date;
    if (!startStr) return "2026-09-21";
    const parts = String(startStr).split("-").map(Number);
    if (parts.length !== 3 || parts.some(isNaN)) return "2026-09-21";
    const d = new Date(parts[0], parts[1] - 1, parts[2]);
    const day = d.getDay();
    const offset = day === 1 ? 0 : day === 0 ? 1 : 8 - day;
    d.setDate(d.getDate() + offset);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  })();

  const handleExportIcal = () => {
    const effectiveMode = !isAuthenticated && mode === "student" ? "course" : mode;
    const q = new URLSearchParams({
      mode: effectiveMode,
      identifier: identifier || "",
      period: period || "",
      faculty: faculty || "",
      format: "ics",
    });
    const basePath = isAuthenticated
      ? "/api/academics/portal/timetable"
      : "/api/academics/public/timetable";
    window.open(`${basePath}?${q.toString()}`, "_blank");
  };

  const handlePrint = () => {
    window.print();
  };

  return (
    <div className="space-y-6">
      {/* Header & Modes */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-5">
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2.5 py-0.5 text-[11px] font-bold rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                TUKE MAIS PORTAL
              </span>
              <h1 className="text-xl font-bold text-white tracking-wide">University Timetables</h1>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Live automated scheduling matrix for academic year 2026/2027 • 4-Semester 200 ECTS Curricula
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleExportIcal}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 rounded-xl transition shadow-sm"
              title="Download iCal .ics for Google/Apple Calendar"
            >
              <Download className="w-3.5 h-3.5 text-indigo-400" />
              <span>iCal Export</span>
            </button>
            <button
              onClick={handlePrint}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 rounded-xl transition shadow-sm"
            >
              <Printer className="w-3.5 h-3.5 text-slate-400" />
              <span>Print</span>
            </button>
          </div>
        </div>

        {/* Mode Selectors */}
        <div className={`grid gap-2 mb-4 ${isAuthenticated ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-1 sm:grid-cols-3"}`}>
          {[
            ...(isAuthenticated ? [{ id: "student", label: "Student Timetable", icon: User }] : []),
            { id: "room", label: "Room Timetable", icon: Building2 },
            { id: "teacher", label: "Teacher Timetable", icon: Layers },
            { id: "course", label: "Course Timetable", icon: BookOpen },
          ].map((m) => {
            const Icon = m.icon;
            const active = mode === m.id;
            return (
              <button
                key={m.id}
                onClick={() => {
                  setMode(m.id);
                  if (m.id === "student" && role === "STUDENT" && user?.roll_number) {
                    setIdentifier(user.roll_number);
                  } else if (m.id === "teacher" && role === "LECTURER" && user?.staff_code) {
                    setIdentifier(user.staff_code);
                  } else {
                    setIdentifier("");
                  }
                }}
                className={`flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl text-xs font-semibold border transition ${
                  active
                    ? "bg-indigo-600 border-indigo-500 text-white shadow-lg shadow-indigo-600/30"
                    : "bg-slate-800/60 border-slate-800 text-slate-300 hover:bg-slate-800"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{m.label}</span>
              </button>
            );
          })}
        </div>

        {/* Search & Filter Bar */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 pt-2">
          {/* Identifier Input / Dropdown */}
          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">
              {mode === "student" && "Roll Number / ID"}
              {mode === "room" && "Room"}
              {mode === "teacher" && "Staff Code / ID"}
              {mode === "course" && "Course"}
            </label>
            {mode === "room" ? (
              <select
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                className="w-full bg-slate-900 text-slate-100 border border-slate-700 text-xs rounded-lg px-3 py-2 cursor-pointer focus:outline-none focus:border-indigo-500"
              >
                <option value="" className="bg-slate-900 text-slate-100">
                  All Campus Rooms ({roomsList.length})
                </option>
                {roomsList.map((r) => (
                  <option key={r.id} value={r.room_code} className="bg-slate-900 text-slate-100">
                    {r.room_code} ({r.building} • Cap: {r.capacity})
                  </option>
                ))}
              </select>
            ) : mode === "course" ? (
              <select
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                className="w-full bg-slate-900 text-slate-100 border border-slate-700 text-xs rounded-lg px-3 py-2 cursor-pointer focus:outline-none focus:border-indigo-500"
              >
                <option value="" className="bg-slate-900 text-slate-100">
                  All Courses ({coursesList.length})
                </option>
                {coursesList.map((c) => (
                  <option key={c.id} value={c.code} className="bg-slate-900 text-slate-100">
                    {c.code} — {c.title}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                placeholder={mode === "student" ? "e.g. 23INF001" : "e.g. FAC101"}
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 text-xs text-slate-100 rounded-lg px-3 py-2 focus:outline-none focus:border-indigo-500"
              />
            )}
          </div>

          {/* Faculty */}
          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">Faculty</label>
            <select
              value={faculty}
              onChange={(e) => setFaculty(e.target.value)}
              className="w-full bg-slate-900 text-slate-100 border border-slate-700 text-xs rounded-lg px-3 py-2 cursor-pointer focus:outline-none focus:border-indigo-500"
            >
              <option value="" className="bg-slate-900 text-slate-100">All Faculties</option>
              {FACULTIES.map((f) => (
                <option key={f.code} value={f.code} className="bg-slate-900 text-slate-100">
                  {f.code} - {f.name.slice(0, 28)}...
                </option>
              ))}
            </select>
          </div>

          {/* Semester Period */}
          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">Academic Period</label>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              className="w-full bg-slate-900 text-slate-100 border border-slate-700 text-xs rounded-lg px-3 py-2 cursor-pointer focus:outline-none focus:border-indigo-500"
            >
              {semestersList.length > 0 ? (
                semestersList.map((s) => (
                  <option key={s.id} value={s.code} className="bg-slate-900 text-slate-100">
                    {s.code} {s.is_active ? "(Active)" : ""}
                  </option>
                ))
              ) : (
                <>
                  <option value="2026-WT" className="bg-slate-900 text-slate-100">2026/2027 Winter (Active)</option>
                  <option value="2027-ST" className="bg-slate-900 text-slate-100">2026/2027 Summer (Electives Open)</option>
                  <option value="2027-WT" className="bg-slate-900 text-slate-100">2027/2028 Winter</option>
                  <option value="2028-ST" className="bg-slate-900 text-slate-100">2027/2028 Summer</option>
                </>
              )}
            </select>
          </div>

          {/* Study Group */}
          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">Study Group</label>
            <select
              value={studyGroup}
              onChange={(e) => setStudyGroup(e.target.value)}
              className="w-full bg-slate-900 text-slate-100 border border-slate-700 text-xs rounded-lg px-3 py-2 cursor-pointer focus:outline-none focus:border-indigo-500"
            >
              <option value="1-INF-A" className="bg-slate-900 text-slate-100">1-INF-A (Year 1)</option>
              <option value="1-INF-B" className="bg-slate-900 text-slate-100">1-INF-B (Year 1)</option>
              <option value="2-INF-A" className="bg-slate-900 text-slate-100">2-INF-A (Year 2)</option>
              <option value="2-INF-B" className="bg-slate-900 text-slate-100">2-INF-B (Year 2)</option>
            </select>
          </div>

          {/* Action Search */}
          <div className="flex items-end gap-2">
            <button
              onClick={fetchTimetable}
              className="flex-1 flex items-center justify-center gap-1.5 bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold py-1.5 px-3 rounded-lg transition"
            >
              <Search className="w-3.5 h-3.5" />
              <span>Search</span>
            </button>
            <div className="flex border border-slate-700 rounded-lg overflow-hidden shrink-0">
              <button
                onClick={() => setView("week")}
                className={`px-2.5 py-1.5 text-xs font-semibold ${
                  view === "week" ? "bg-slate-700 text-white" : "bg-slate-800 text-slate-400"
                }`}
              >
                Week
              </button>
              <button
                onClick={() => setView("calendar")}
                className={`px-2.5 py-1.5 text-xs font-semibold ${
                  view === "calendar" ? "bg-slate-700 text-white" : "bg-slate-800 text-slate-400"
                }`}
              >
                Calendar
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Main View Area */}
      {loading ? (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-12 text-center text-slate-400">
          <div className="w-8 h-8 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-xs">Loading campus timetable data...</p>
        </div>
      ) : error ? (
        <div className="bg-rose-500/10 border border-rose-500/20 text-rose-300 p-4 rounded-xl text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : view === "week" ? (
        <TukeWeeklyTimetable
          events={slots}
          weekStart={computedWeekStart}
          programName={`${mode.toUpperCase()} Timetable${identifier ? ` (${identifier})` : ""}`}
          studyYear={studyGroup}
          semesterCode={period}
          dateRange="Academic Year 2026/2027"
          onExportIcs={handleExportIcal}
        />
      ) : (
        /* Calendar View with Fixed Exam Months */
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-6">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <Calendar className="w-4 h-4 text-indigo-400" />
              <span>Academic Year 2026/2027 Calendar & Fixed Exam Windows</span>
            </h3>
            <span className="text-xs text-slate-400">
              WT Exam Window: Jan & Feb • ST Exam Window: May & Jun
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-4 bg-slate-800/50 border border-slate-700/60 rounded-xl space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-indigo-300 uppercase">Winter Term (WT) Exams</span>
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300">
                  January & February
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Scheduled end-semester assessments for 2026-WT courses.
              </p>
              <div className="space-y-2 mt-2">
                {exams.filter(e => (e.exam_date || "").includes("-01-") || (e.exam_date || "").includes("-02-")).length === 0 ? (
                  <p className="text-xs text-slate-500 italic py-2">No WT exams registered yet.</p>
                ) : (
                  exams.filter(e => (e.exam_date || "").includes("-01-") || (e.exam_date || "").includes("-02-")).map((e) => (
                    <div key={e.id} className="p-2.5 bg-slate-900 border border-indigo-900/50 rounded-lg text-xs flex justify-between items-center">
                      <div>
                        <span className="font-bold text-white">{e.course_code}</span>
                        <span className="text-slate-400 ml-2">{e.exam_date} ({e.start_time}-{e.end_time})</span>
                      </div>
                      <span className="font-semibold text-indigo-400">{typeof e.room === 'object' ? (e.room?.name || e.room?.room_number || e.room?.room_code) : (e.room || e.classroom)}</span>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="p-4 bg-slate-800/50 border border-slate-700/60 rounded-xl space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-emerald-300 uppercase">Summer Term (ST) Exams</span>
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300">
                  May & June
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Scheduled end-semester assessments for 2027-ST courses.
              </p>
              <div className="space-y-2 mt-2">
                {exams.filter(e => (e.exam_date || "").includes("-05-") || (e.exam_date || "").includes("-06-")).length === 0 ? (
                  <p className="text-xs text-slate-500 italic py-2">No ST exams scheduled yet.</p>
                ) : (
                  exams.filter(e => (e.exam_date || "").includes("-05-") || (e.exam_date || "").includes("-06-")).map((e) => (
                    <div key={e.id} className="p-2.5 bg-slate-900 border border-emerald-900/50 rounded-lg text-xs flex justify-between items-center">
                      <div>
                        <span className="font-bold text-white">{e.course_code}</span>
                        <span className="text-slate-400 ml-2">{e.exam_date} ({e.start_time}-{e.end_time})</span>
                      </div>
                      <span className="font-semibold text-emerald-400">{typeof e.room === 'object' ? (e.room?.name || e.room?.room_number || e.room?.room_code) : (e.room || e.classroom)}</span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
