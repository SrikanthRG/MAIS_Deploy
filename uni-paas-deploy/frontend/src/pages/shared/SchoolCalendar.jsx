/**
 * frontend/src/pages/shared/SchoolCalendar.jsx
 * Hierarchical Timetable Calendar (Semester > Month > Week) supporting:
 * - mode="public": Unauthenticated Campus Directory School Calendar (/directory/calendar)
 * - mode="student": Personalized Enrolled-Only Calendar (/student/calendar)
 * - mode="lecturer": Personalized Allocated-Teaching Calendar (/lecturer/calendar)
 */
import React, { useState, useEffect, useMemo, useCallback } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Calendar as CalendarIcon, ChevronRight, ChevronLeft, Download, Printer,
  Filter, BookOpen, Layers, Clock, MapPin, Check, Search, Sparkles, CalendarCheck, Lock
} from "lucide-react";
import { apiRequest } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import TukeWeeklyTimetable from "../../components/TukeWeeklyTimetable";

export default function SchoolCalendar({ mode = "public" }) {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const isPersonal = mode === "student" || mode === "lecturer";

  // Navigation & Zoom State
  const [view, setView] = useState(isPersonal ? "week" : "semester"); // "semester" | "month" | "week"
  const [semesters, setSemesters] = useState([]);
  const [selectedSemesterId, setSelectedSemesterId] = useState("");
  const [selectedMonth, setSelectedMonth] = useState(""); // "YYYY-MM"
  const [selectedWeekStart, setSelectedWeekStart] = useState(""); // "YYYY-MM-DD"

  // Filter State
  const [selectedDegreeId, setSelectedDegreeId] = useState("");
  const [selectedFacultyCode, setSelectedFacultyCode] = useState("");
  const [selectedCourseIds, setSelectedCourseIds] = useState([]);
  const [selectedRoomId, setSelectedRoomId] = useState("");

  // Data State
  const [calendarData, setCalendarData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [rooms, setRooms] = useState([]);

  // Room Popover state
  const [activeRoomPopover, setActiveRoomPopover] = useState(null);

  // Reset filters when switching between /directory/calendar, /student/calendar, and /lecturer/calendar
  useEffect(() => {
    setView(mode === "student" || mode === "lecturer" ? "week" : "semester");
    setCalendarData(null);
    setSelectedDegreeId("");
    setSelectedFacultyCode("");
    setSelectedCourseIds([]);
    setSelectedRoomId("");
    setSelectedMonth("");
    setSelectedWeekStart("");
  }, [mode]);

  // 1. Fetch Semesters & Rooms Catalog (Public Zero-PII)
  const fetchSemestersCatalog = useCallback(() => {
    apiRequest("/api/academics/public/semesters", { skipAuthRedirect: true })
      .then((res) => {
        const list = res.semesters || [];
        setSemesters(list);
        const paramSemId = searchParams.get("semester_id");
        const matched = paramSemId && list.find((s) => String(s.id) === String(paramSemId));
        const active = matched || list.find((s) => s.is_active) || list[0];
        if (active && !selectedSemesterId) {
          setSelectedSemesterId(String(active.id));
        }
      })
      .catch(() => setSemesters([]));
  }, [searchParams, selectedSemesterId]);

  useEffect(() => {
    apiRequest("/api/academics/public/rooms", { skipAuthRedirect: true })
      .then((res) => setRooms(res.rooms || []))
      .catch(() => setRooms([]));
    fetchSemestersCatalog();
  }, []);

  // Sync URL ?semester_id= changes
  useEffect(() => {
    const qSem = searchParams.get("semester_id");
    if (qSem && String(qSem) !== String(selectedSemesterId)) {
      setSelectedSemesterId(String(qSem));
      setSelectedCourseIds([]);
      setSelectedMonth("");
      setSelectedWeekStart("");
    }
  }, [searchParams]);

  const snapToMonday = (dateStr) => {
    if (!dateStr) return "";
    const parts = String(dateStr).split("-").map(Number);
    if (parts.length !== 3 || parts.some(isNaN)) return dateStr;
    const d = new Date(parts[0], parts[1] - 1, parts[2]);
    const day = d.getDay();
    const diff = day === 0 ? -6 : 1 - day;
    d.setDate(d.getDate() + diff);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  };

  const firstMondayOnOrAfter = (dateStr) => {
    if (!dateStr) return "";
    const parts = String(dateStr).split("-").map(Number);
    if (parts.length !== 3 || parts.some(isNaN)) return dateStr;
    const d = new Date(parts[0], parts[1] - 1, parts[2]);
    const day = d.getDay();
    const offset = day === 1 ? 0 : day === 0 ? 1 : 8 - day;
    d.setDate(d.getDate() + offset);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  };

  const shiftWeek = (deltaDays) => {
    const base = selectedWeekStart || calendarData?.semester?.first_teaching_monday || firstMondayOnOrAfter(calendarData?.semester?.start_date) || "2026-09-21";
    const parts = String(base).split("-").map(Number);
    const d = new Date(parts[0], parts[1] - 1, parts[2]);
    d.setDate(d.getDate() + deltaDays);
    setSelectedWeekStart(
      `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
    );
  };

  const getCalendarBaseEndpoint = () => {
    if (mode === "student") return "/api/academics/student/calendar";
    if (mode === "lecturer") return "/api/academics/lecturer/calendar";
    return "/api/academics/public/calendar";
  };

  // 2. Fetch Hierarchical Calendar Data
  const fetchCalendar = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        view: view,
      });
      if (selectedSemesterId) params.append("semester_id", selectedSemesterId);
      if (selectedDegreeId && !isPersonal) params.append("degree_id", selectedDegreeId);
      if (selectedFacultyCode) params.append("faculty_code", selectedFacultyCode);
      if (selectedCourseIds.length > 0) {
        params.append("course_ids", selectedCourseIds.join(","));
      }
      if (selectedRoomId) params.append("room_id", selectedRoomId);
      if (selectedMonth && view === "month") params.append("month", selectedMonth);
      if (selectedWeekStart && view === "week") params.append("week_start", selectedWeekStart);

      const endpoint = getCalendarBaseEndpoint();
      const res = await apiRequest(`${endpoint}?${params.toString()}`, {
        skipAuthRedirect: mode === "public",
      });
      setCalendarData(res);

      if (!selectedMonth && res.semester?.months?.length > 0) {
        setSelectedMonth(res.semester.months[0].year_month);
      }
      if (!selectedWeekStart && (res.semester?.first_teaching_monday || res.semester?.start_date)) {
        setSelectedWeekStart(
          res.semester?.first_teaching_monday || firstMondayOnOrAfter(res.semester.start_date)
        );
      }
    } catch (err) {
      console.error("Calendar fetch error:", err);
    } finally {
      setLoading(false);
    }
  }, [mode, view, selectedSemesterId, selectedMonth, selectedWeekStart, selectedDegreeId, selectedFacultyCode, selectedCourseIds, selectedRoomId]);

  useEffect(() => {
    fetchCalendar();
  }, [fetchCalendar]);

  // Auto-update calendar whenever courses are registered/dropped or window regains focus
  useEffect(() => {
    const refresh = () => {
      fetchCalendar();
      fetchSemestersCatalog();
    };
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
  }, [fetchCalendar, fetchSemestersCatalog]);

  // Export .ics handler
  const handleExportIcs = () => {
    const params = new URLSearchParams();
    if (selectedSemesterId) params.append("semester_id", selectedSemesterId);
    if (selectedCourseIds.length > 0) params.append("course_ids", selectedCourseIds.join(","));
    if (selectedDegreeId && !isPersonal) params.append("degree_id", selectedDegreeId);
    if (selectedFacultyCode) params.append("faculty_code", selectedFacultyCode);
    const base = getCalendarBaseEndpoint();
    window.open(`${base}/export.ics?${params.toString()}`, "_blank");
  };

  // Toggle Course in Picker
  const toggleCourse = (courseId) => {
    setSelectedCourseIds((prev) =>
      prev.includes(courseId) ? prev.filter((id) => id !== courseId) : [...prev, courseId]
    );
  };

  // Derived Faculty options from campus rooms
  const facultyOptions = useMemo(() => {
    const map = new Map();
    rooms.forEach((r) => {
      if (r.faculty_code) {
        map.set(r.faculty_code, r.faculty_name || r.faculty_code);
      }
    });
    if (map.size === 0) {
      return [
        { code: "FEI", name: "Faculty of Electrical Engineering & Informatics" },
        { code: "FBERG", name: "Faculty of Mining, Ecology & Geotechnology" },
        { code: "SjF", name: "Faculty of Mechanical Engineering" },
        { code: "StF", name: "Faculty of Civil Engineering" },
        { code: "EkF", name: "Faculty of Economics" },
      ];
    }
    return Array.from(map.entries()).map(([code, name]) => ({ code, name }));
  }, [rooms]);

  // Rooms filtered by selected faculty
  const filteredRooms = useMemo(() => {
    if (!selectedFacultyCode) return rooms;
    return rooms.filter((r) => r.faculty_code === selectedFacultyCode);
  }, [rooms, selectedFacultyCode]);

  // Semester weeks for Week <select> dropdown
  const semesterWeeks = useMemo(() => {
    const startStr = calendarData?.semester?.start_date;
    const endStr = calendarData?.semester?.end_date;
    if (!startStr || !endStr) return calendarData?.weeks || [];
    const sParts = String(startStr).split("-").map(Number);
    const eParts = String(endStr).split("-").map(Number);
    if (sParts.length !== 3 || eParts.length !== 3) return calendarData?.weeks || [];

    const teachingStartMonStr = calendarData?.semester?.first_teaching_monday || firstMondayOnOrAfter(startStr);
    const snappedStartMonStr = snapToMonday(startStr);
    const firstMon = teachingStartMonStr.split("-").map(Number);
    let cur = new Date(firstMon[0], firstMon[1] - 1, firstMon[2]);
    const endD = new Date(eParts[0], eParts[1] - 1, eParts[2]);
    const list = [];
    if (snappedStartMonStr && snappedStartMonStr < teachingStartMonStr) {
      const pParts = snappedStartMonStr.split("-").map(Number);
      const pSun = new Date(pParts[0], pParts[1] - 1, pParts[2] + 6);
      const pEnd = `${pSun.getFullYear()}-${String(pSun.getMonth() + 1).padStart(2, "0")}-${String(pSun.getDate()).padStart(2, "0")}`;
      list.push({
        week_number: 0,
        week_start: snappedStartMonStr,
        week_end: pEnd,
        label: `Orientation Week (${snappedStartMonStr} – ${pEnd})`,
      });
    }
    let idx = 1;
    while (cur <= endD && idx <= 26) {
      const wStart = `${cur.getFullYear()}-${String(cur.getMonth() + 1).padStart(2, "0")}-${String(cur.getDate()).padStart(2, "0")}`;
      const sun = new Date(cur);
      sun.setDate(sun.getDate() + 6);
      const wEnd = `${sun.getFullYear()}-${String(sun.getMonth() + 1).padStart(2, "0")}-${String(sun.getDate()).padStart(2, "0")}`;
      list.push({
        week_number: idx,
        week_start: wStart,
        week_end: wEnd,
        label: `Week ${idx} (${wStart} – ${wEnd})`,
      });
      cur.setDate(cur.getDate() + 7);
      idx += 1;
    }
    return list;
  }, [calendarData]);

  // Filtered available courses for the Course Scope dropdown & pills
  const filteredAvailableCourses = useMemo(() => {
    if (!calendarData?.available_courses) return [];
    let list = calendarData.available_courses;
    if (selectedDegreeId && !isPersonal) {
      list = list.filter((c) => String(c.degree_id) === String(selectedDegreeId));
    }
    if (selectedFacultyCode) {
      list = list.filter((c) => !c.faculty_code || c.faculty_code === selectedFacultyCode);
    }
    return list;
  }, [calendarData, selectedDegreeId, selectedFacultyCode, isPersonal]);

  // Filter events by Faculty if selected
  const displayedEvents = useMemo(() => {
    const evs = calendarData?.events || [];
    if (!selectedFacultyCode) return evs;
    const allowedRoomIds = new Set(filteredRooms.map((r) => String(r.id)));
    const allowedRoomCodes = new Set(
      filteredRooms.flatMap((r) => [r.room_code, r.room_number].filter(Boolean).map((x) => String(x).toUpperCase()))
    );
    return evs.filter(
      (ev) =>
        ev.faculty_code === selectedFacultyCode ||
        (ev.room_id && allowedRoomIds.has(String(ev.room_id))) ||
        (ev.room?.id && allowedRoomIds.has(String(ev.room.id))) ||
        (ev.room_code && allowedRoomCodes.has(String(ev.room_code).toUpperCase())) ||
        (ev.room_number && allowedRoomCodes.has(String(ev.room_number).toUpperCase()))
    );
  }, [calendarData, selectedFacultyCode, filteredRooms]);

  const coreCount = useMemo(
    () => (calendarData?.available_courses || []).filter((c) => c.is_compulsory || c.course_type === "CORE").length,
    [calendarData]
  );
  const electiveCount = useMemo(
    () => (calendarData?.available_courses || []).filter((c) => !c.is_compulsory && c.course_type !== "CORE").length,
    [calendarData]
  );

  // Month Grid Calculation (for Level 2 View)
  const monthCalendarGrid = useMemo(() => {
    if (view !== "month" || !selectedMonth) return [];

    const [year, month] = selectedMonth.split("-").map(Number);
    const firstDay = new Date(year, month - 1, 1);
    const lastDay = new Date(year, month, 0);

    // Day of week index 0 (Mon) to 6 (Sun)
    let startDayOfWeek = firstDay.getDay() - 1;
    if (startDayOfWeek === -1) startDayOfWeek = 6;

    const totalDays = lastDay.getDate();
    const daysArray = [];

    // Padding for previous month
    for (let i = 0; i < startDayOfWeek; i++) {
      daysArray.push({ isPadding: true, key: `pad-prev-${i}` });
    }

    // Actual month days
    for (let d = 1; d <= totalDays; d++) {
      const dateStr = `${year}-${String(month).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
      const dayEvents = displayedEvents.filter((e) => e.date === dateStr);
      daysArray.push({
        isPadding: false,
        dayNum: d,
        dateStr,
        events: dayEvents,
        key: `day-${d}`,
      });
    }

    return daysArray;
  }, [view, selectedMonth, displayedEvents]);

  const headerTitle =
    mode === "student"
      ? "My Student Calendar — Enrolled Courses & Exams"
      : mode === "lecturer"
      ? "My Teaching Calendar — Allocated Courses & Exams"
      : "Public School Calendar & Timetable Explorer";

  const headerSubtitle =
    mode === "student"
      ? "Personalized schedule strictly scoped to your ENROLLED courses"
      : mode === "lecturer"
      ? "Personalized teaching schedule strictly scoped to your allocated courses"
      : "TUKE Public Academic Calendar (No login required • Zero PII)";

  const enrolledCount = calendarData?.available_courses?.length || 0;

  return (
    <div className="space-y-6 max-w-7xl mx-auto px-4 py-6">
      {/* ── 4-STEP HIERARCHICAL DRILL-DOWN WORKFLOW ─────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className={`w-2.5 h-2.5 rounded-full animate-pulse ${isPersonal ? "bg-emerald-500" : "bg-indigo-500"}`} />
            <h2 className="text-sm font-bold text-white uppercase tracking-wider">
              {headerTitle}
            </h2>
            {mode === "student" && (
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                Showing {enrolledCount} Enrolled ({coreCount} Core + {electiveCount} Elective)
              </span>
            )}
            {mode === "student" && calendarData?.semester?.registration_locked && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-500/15 text-rose-300 border border-rose-500/30">
                <Lock className="w-3 h-3" /> Registrations Locked
              </span>
            )}
            {mode === "lecturer" && (
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                Your Teaching &amp; Exam Schedule ({enrolledCount} Allocated)
              </span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="text-xs text-slate-400 font-mono">
              {headerSubtitle}
            </span>
            {mode === "lecturer" && (
              <Link
                to="/lecturer/scheduler"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white shadow-sm transition"
              >
                <CalendarCheck className="w-3.5 h-3.5" />
                <span>Open Class Scheduler</span>
              </Link>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
          {/* Step 1: Course Scope */}
          <div className="p-3 rounded-xl bg-slate-950/60 border border-slate-800 flex flex-col justify-between space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-bold text-indigo-400">Step 1: Course Scope</span>
              <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-slate-800 text-slate-300">
                {selectedCourseIds.length > 0
                  ? `${selectedCourseIds.length} Selected`
                  : mode === "student"
                  ? `Enrolled (${calendarData?.available_courses?.length || 0})`
                  : mode === "lecturer"
                  ? `Allocated (${calendarData?.available_courses?.length || 0})`
                  : "All Courses"}
              </span>
            </div>
            <select
              aria-label="Course Scope"
              value={
                selectedCourseIds.length === 1
                  ? String(selectedCourseIds[0])
                  : selectedCourseIds.length > 1
                  ? "MULTI"
                  : "ALL"
              }
              onChange={(e) => {
                const val = e.target.value;
                if (val === "ALL") {
                  setSelectedCourseIds([]);
                } else if (val !== "MULTI") {
                  setSelectedCourseIds([Number(val)]);
                }
              }}
              className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
            >
              <option value="ALL" className="bg-slate-900 text-slate-100">
                {isPersonal ? "All Enrolled / Available Courses" : "All Courses"}
              </option>
              {selectedCourseIds.length > 1 && (
                <option value="MULTI" disabled className="bg-slate-900 text-slate-300">
                  {selectedCourseIds.length} Selected Courses
                </option>
              )}
              {filteredAvailableCourses.map((c) => (
                <option key={c.id} value={String(c.id)} className="bg-slate-900 text-slate-100">
                  [{c.is_compulsory || c.course_type === "CORE" ? "CORE" : c.is_open_elective ? "OPEN ELEC" : "ELECTIVE"}] {c.code} — {c.title}
                </option>
              ))}
            </select>
          </div>

          {/* Step 2: Semester Selection */}
          <div className="p-3 rounded-xl bg-slate-950/60 border border-slate-800 flex flex-col justify-between space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-bold text-indigo-400">Step 2: Semester</span>
              <span className="text-[10px] text-emerald-400 font-semibold">
                {semesters.find((s) => String(s.id) === String(selectedSemesterId))?.is_active ? "Active" : "Term"}
              </span>
            </div>
            <select
              aria-label="Semester"
              value={selectedSemesterId}
              onChange={(e) => {
                const nextId = e.target.value;
                setSelectedSemesterId(nextId);
                setSelectedCourseIds([]);
                setSelectedMonth("");
                setSelectedWeekStart("");
                if (searchParams.has("semester_id")) {
                  const nextParams = new URLSearchParams(searchParams);
                  nextParams.set("semester_id", nextId);
                  setSearchParams(nextParams, { replace: true });
                }
              }}
              className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
            >
              {semesters.length > 0 ? (
                semesters.map((s) => (
                  <option key={s.id} value={s.id} className="bg-slate-900 text-slate-100">
                    {s.code} {s.is_active ? "(Active)" : ""}
                  </option>
                ))
              ) : (
                <option value={selectedSemesterId} className="bg-slate-900 text-slate-100">
                  {calendarData?.semester?.code || "2026-WT"}
                </option>
              )}
            </select>
          </div>

          {/* Step 3: Month Selection with Exam Highlight */}
          <div className="p-3 rounded-xl bg-slate-950/60 border border-slate-800 flex flex-col justify-between space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-bold text-indigo-400">Step 3: Month</span>
              {calendarData?.semester?.months?.find((m) => m.year_month === selectedMonth)?.is_exam_period && (
                <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/30">
                  Exam Period
                </span>
              )}
            </div>
            <select
              aria-label="Month"
              value={selectedMonth}
              onChange={(e) => {
                setSelectedMonth(e.target.value);
                setView("month");
              }}
              className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
            >
              {calendarData?.semester?.months?.map((m) => (
                <option key={m.year_month} value={m.year_month} className="bg-slate-900 text-slate-100">
                  {m.label} {m.is_exam_period ? "(Exam Month)" : ""}
                </option>
              ))}
            </select>
          </div>

          {/* Step 4: Week Selection */}
          <div className="p-3 rounded-xl bg-slate-950/60 border border-slate-800 flex flex-col justify-between space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-bold text-indigo-400">Step 4: Week</span>
              <span className="text-[10px] text-slate-400">07:00–20:00 Grid</span>
            </div>
            <select
              aria-label="Week"
              value={selectedWeekStart}
              onChange={(e) => {
                setSelectedWeekStart(e.target.value);
                setView("week");
              }}
              className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
            >
              {semesterWeeks.length > 0 ? (
                semesterWeeks.map((w) => (
                  <option key={w.week_start} value={w.week_start} className="bg-slate-900 text-slate-100">
                    {w.label}
                  </option>
                ))
              ) : (
                <option value={selectedWeekStart} className="bg-slate-900 text-slate-100">
                  Week of {selectedWeekStart || "2026-09-21"}
                </option>
              )}
            </select>
          </div>
        </div>
      </div>

      {/* ── Breadcrumb Zoom Bar ────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-2 text-sm">
          {/* Level 1: Semester */}
          <button
            type="button"
            onClick={() => setView("semester")}
            className={`font-semibold transition ${
              view === "semester"
                ? "text-indigo-400 font-bold"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Semester {calendarData?.semester?.code || "2026-WT"}
          </button>

          {/* Level 2: Month */}
          {(view === "month" || view === "week") && (
            <>
              <ChevronRight className="w-4 h-4 text-slate-600" />
              <button
                type="button"
                onClick={() => setView("month")}
                className={`transition ${
                  view === "month"
                    ? "text-indigo-400 font-bold"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {calendarData?.semester?.months?.find((m) => m.year_month === selectedMonth)?.label || selectedMonth}
              </button>
            </>
          )}

          {/* Level 3: Week */}
          {view === "week" && (
            <>
              <ChevronRight className="w-4 h-4 text-slate-600" />
              <span className="text-indigo-400 font-bold">
                Week of {selectedWeekStart}
              </span>
            </>
          )}
        </div>

        {/* View Zoom Pills */}
        <div className="flex items-center gap-1 bg-slate-950 p-1 rounded-lg border border-slate-800 text-xs font-medium">
          <button
            type="button"
            onClick={() => setView("semester")}
            className={`px-3 py-1 rounded-md transition ${
              view === "semester" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Semester
          </button>
          <button
            type="button"
            onClick={() => setView("month")}
            className={`px-3 py-1 rounded-md transition ${
              view === "month" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Month
          </button>
          <button
            type="button"
            onClick={() => setView("week")}
            className={`px-3 py-1 rounded-md transition ${
              view === "week" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Week
          </button>
        </div>
      </div>

      {/* ── Interactive Filter & Multi-Course Bar ──────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            {/* Study Programme / Degree Picker (Public School Calendar only) */}
            {!isPersonal && (
              <div>
                <select
                  aria-label="Study Programme"
                  value={selectedDegreeId}
                  onChange={(e) => {
                    setSelectedDegreeId(e.target.value);
                    setSelectedCourseIds([]);
                  }}
                  className="bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
                >
                  <option value="" className="bg-slate-900 text-slate-100">
                    All Study Programmes ({calendarData?.available_degrees?.length || 11})
                  </option>
                  {calendarData?.available_degrees?.map((d) => (
                    <option key={d.id} value={d.id} className="bg-slate-900 text-slate-100">
                      {d.code} — {d.name}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {/* Faculty Filter */}
            <div>
              <select
                aria-label="Faculty"
                value={selectedFacultyCode}
                onChange={(e) => {
                  const fac = e.target.value;
                  setSelectedFacultyCode(fac);
                  setSelectedCourseIds([]);
                  if (fac && selectedRoomId) {
                    const rm = rooms.find((r) => String(r.id) === String(selectedRoomId));
                    if (rm && rm.faculty_code !== fac) setSelectedRoomId("");
                  }
                }}
                className="bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
              >
                <option value="" className="bg-slate-900 text-slate-100">All Faculties</option>
                {facultyOptions.map((f) => (
                  <option key={f.code} value={f.code} className="bg-slate-900 text-slate-100">
                    {f.code} — {f.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Room Filter */}
            <div>
              <select
                aria-label="Room"
                value={selectedRoomId}
                onChange={(e) => setSelectedRoomId(e.target.value)}
                className="bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
              >
                <option value="" className="bg-slate-900 text-slate-100">All Campus Rooms ({filteredRooms.length})</option>
                {filteredRooms.map((r) => (
                  <option key={r.id} value={r.id} className="bg-slate-900 text-slate-100">
                    {r.name || r.room_number} ({r.building})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleExportIcs}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium border border-slate-700 flex items-center gap-1.5 transition"
            >
              <Download className="w-3.5 h-3.5" />
              Export .ics
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium border border-slate-700 flex items-center gap-1.5 transition"
            >
              <Printer className="w-3.5 h-3.5" />
              Print
            </button>
          </div>
        </div>

        {/* Multi-Course Picker Pills */}
        <div className="pt-3 border-t border-slate-800 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">
              {isPersonal ? "Filter My Courses" : "Multi-Select Specific Courses"} ({selectedCourseIds.length} selected):
            </span>
            {selectedCourseIds.length > 0 && (
              <button
                type="button"
                onClick={() => setSelectedCourseIds([])}
                className="text-[11px] text-indigo-400 hover:underline"
              >
                Clear Selected Courses
              </button>
            )}
          </div>

          <div className="flex flex-wrap gap-1.5 max-h-24 overflow-y-auto pr-1">
            {filteredAvailableCourses.map((c) => {
              const isSelected = selectedCourseIds.includes(c.id);
              const isCore = c.is_compulsory || c.course_type === "CORE";
              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => toggleCourse(c.id)}
                  className={`px-2.5 py-1 rounded-full text-xs font-medium border transition flex items-center gap-1 ${
                    isSelected
                      ? "bg-indigo-600 text-white border-indigo-500 shadow-sm"
                      : "bg-slate-950 text-slate-300 border-slate-800 hover:border-slate-700"
                  }`}
                >
                  {isSelected && <Check className="w-3 h-3" />}
                  <span
                    className={`px-1 py-0 rounded text-[9px] font-bold uppercase ${
                      isCore ? "bg-emerald-500/20 text-emerald-300" : "bg-sky-500/20 text-sky-300"
                    }`}
                  >
                    {isCore ? "CORE" : "ELEC"}
                  </span>
                  <span>{c.code}</span>
                  <span className="text-[10px] opacity-75">({c.title})</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* ── Level 1: Semester View (Visual Monthly Cards) ──────────────────── */}
      {view === "semester" && (
        <div className="space-y-4">
          <h2 className="text-base font-bold text-white">Semester Academic Timeline Overview</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {calendarData?.semester?.months?.map((m) => (
              <div
                key={m.year_month}
                onClick={() => {
                  setSelectedMonth(m.year_month);
                  setView("month");
                }}
                className={`p-5 rounded-xl border transition cursor-pointer group ${
                  m.is_exam_month
                    ? "bg-amber-950/20 border-amber-500/40 hover:border-amber-400"
                    : "bg-slate-900 border-slate-800 hover:border-indigo-500/60"
                }`}
              >
                <div className="flex items-center justify-between mb-3">
                  <h3 className="font-bold text-lg text-white group-hover:text-indigo-400 transition">
                    {m.label}
                  </h3>
                  {m.is_exam_month && (
                    <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-amber-500/20 text-amber-300 border border-amber-500/30">
                      FIXED EXAM MONTH
                    </span>
                  )}
                </div>

                <div className="space-y-2 text-xs text-slate-400">
                  <div className="flex items-center justify-between">
                    <span>Scheduled Classes:</span>
                    <strong className="text-white">{m.total_classes} sessions</strong>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>Exams:</span>
                    <strong className="text-amber-300">{m.total_exams} exams</strong>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>Total Contact Hours:</span>
                    <strong className="text-indigo-400">{m.total_hours} hrs</strong>
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs text-indigo-400 font-medium">
                  <span>Drill down to Month View</span>
                  <ChevronRight className="w-4 h-4 group-hover:translate-x-1 transition" />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── Level 2: Month View (7-Column Calendar Grid) ───────────────────── */}
      {view === "month" && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <CalendarIcon className="w-4 h-4 text-indigo-400" />
              Month: {calendarData?.semester?.months?.find((m) => m.year_month === selectedMonth)?.label || selectedMonth}
            </h2>
            <div className="flex items-center gap-2">
              <select
                value={selectedMonth}
                onChange={(e) => setSelectedMonth(e.target.value)}
                className="bg-slate-950 border border-slate-800 rounded px-2.5 py-1 text-xs text-white"
              >
                {calendarData?.semester?.months?.map((m) => (
                  <option key={m.year_month} value={m.year_month}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden shadow-sm">
            {/* Weekday Headers */}
            <div className="grid grid-cols-7 bg-slate-950 border-b border-slate-800 text-center py-2 text-xs font-semibold text-slate-400">
              <span>Mon</span>
              <span>Tue</span>
              <span>Wed</span>
              <span>Thu</span>
              <span>Fri</span>
              <span>Sat</span>
              <span>Sun</span>
            </div>

            {/* Days Grid */}
            <div className="grid grid-cols-7 divide-x divide-y divide-slate-800/60">
              {monthCalendarGrid.map((cell) => {
                if (cell.isPadding) {
                  return <div key={cell.key} className="h-32 bg-slate-950/40 p-1.5" />;
                }
                return (
                  <div
                    key={cell.key}
                    onClick={() => {
                      setSelectedWeekStart(snapToMonday(cell.dateStr));
                      setView("week");
                    }}
                    className="h-32 p-1.5 hover:bg-slate-950/60 transition cursor-pointer flex flex-col justify-between group overflow-hidden"
                  >
                    <div>
                      <span className="text-xs font-semibold text-slate-300 group-hover:text-indigo-400">
                        {cell.dayNum}
                      </span>
                      <div className="mt-1 space-y-1 overflow-y-auto max-h-20">
                        {cell.events.slice(0, 3).map((ev) => (
                          <div
                            key={ev.id}
                            className={`px-1.5 py-0.5 rounded text-[10px] truncate ${
                              ev.event_type === "EXAM"
                                ? "bg-amber-500/20 text-amber-300 border border-amber-500/30"
                                : "bg-indigo-500/15 text-indigo-300 border border-indigo-500/25"
                            }`}
                          >
                            <span className="font-semibold">{ev.course_code}</span> &bull; {ev.start_time}
                          </div>
                        ))}
                        {cell.events.length > 3 && (
                          <span className="text-[9px] text-slate-500 font-medium block">
                            +{cell.events.length - 3} more
                          </span>
                        )}
                      </div>
                    </div>
                    <span className="text-[9px] text-slate-600 group-hover:text-slate-400">
                      View Week &rarr;
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* ── Level 3: Week View (Weekdays Horizontally, Time Slots Vertically) ─ */}
      {view === "week" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <Clock className="w-4 h-4 text-indigo-400" />
              TUKE Official Weekly Timetable Schedule (Week of {selectedWeekStart})
            </h2>
            <div className="flex flex-wrap items-center gap-2">
              {semesterWeeks.length > 0 && (
                <select
                  aria-label="Select Week"
                  value={selectedWeekStart}
                  onChange={(e) => setSelectedWeekStart(e.target.value)}
                  className="bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-1.5 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
                >
                  {semesterWeeks.map((w) => (
                    <option key={w.week_start} value={w.week_start} className="bg-slate-900 text-slate-100">
                      {w.label}
                    </option>
                  ))}
                </select>
              )}
              <button
                type="button"
                onClick={() => shiftWeek(-7)}
                className="px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-xs text-slate-300 flex items-center gap-1 transition"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                Prev Week
              </button>
              <button
                type="button"
                onClick={() => shiftWeek(7)}
                className="px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-xs text-slate-300 flex items-center gap-1 transition"
              >
                Next Week
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setView("month")}
                className="text-xs text-indigo-400 hover:underline ml-2"
              >
                &larr; Back to Month View
              </button>
            </div>
          </div>

          <TukeWeeklyTimetable
            events={displayedEvents}
            weekStart={selectedWeekStart}
            programName={calendarData?.program_name || "TUKE Study Programme"}
            studyYear={calendarData?.study_year || "Academic Year 2026/2027"}
            semesterCode={calendarData?.semester?.code || "2026-WT"}
            dateRange={`${calendarData?.semester?.start_date || "21.09.2026"} – ${calendarData?.semester?.end_date || "22.01.2027"}`}
            onExportIcs={handleExportIcs}
            onRoomClick={(rm) => setActiveRoomPopover(rm)}
          />
        </div>
      )}

      {/* Room Details Modal / Popover */}
      {activeRoomPopover && (
        <div className="fixed inset-0 bg-slate-950/70 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 max-w-sm w-full space-y-3 shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <MapPin className="w-4 h-4 text-indigo-400" />
                {activeRoomPopover.name || activeRoomPopover.room_number}
              </h3>
              <button
                type="button"
                onClick={() => setActiveRoomPopover(null)}
                className="text-slate-400 hover:text-white"
              >
                &times;
              </button>
            </div>
            <div className="text-xs text-slate-300 space-y-1.5">
              <p><strong>Building:</strong> {activeRoomPopover.building}</p>
              <p><strong>Type:</strong> {activeRoomPopover.room_type}</p>
              <p><strong>Capacity:</strong> {activeRoomPopover.capacity} seats</p>
              {activeRoomPopover.facilities?.length > 0 && (
                <div>
                  <strong className="block mb-1">Equipment & Facilities:</strong>
                  <div className="flex flex-wrap gap-1">
                    {activeRoomPopover.facilities.map((fac, idx) => (
                      <span key={idx} className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] text-slate-300">
                        {fac}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
