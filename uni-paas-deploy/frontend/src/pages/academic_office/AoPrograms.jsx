/**
 * frontend/src/pages/academic_office/AoPrograms.jsx
 * Academic Office Portal - Tab 1: Curriculum, Programs & Semester Governance
 * Features: Schools & Departments, UG/PG Programs, Course Catalog with soft-archive,
 * and Semester Governance (Activation, Elective window toggle, Batch rollover).
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  GraduationCap, Building2, BookOpen, Calendar, CheckCircle2,
  AlertCircle, Archive, PlusCircle, Clock, RefreshCw, X, Lock, Unlock
} from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function AoPrograms() {
  const [activeSection, setActiveSection] = useState("semesters"); // "semesters" | "programs" | "courses" | "schools"

  const [semesters, setSemesters] = useState([]);
  const [schools, setSchools] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [programs, setPrograms] = useState([]);
  const [courses, setCourses] = useState([]);

  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);

  // Rollover Confirmation Modal
  const [showRolloverModal, setShowRolloverModal] = useState(false);

  // Elective Window Modal
  const [selectedSemForWindow, setSelectedSemForWindow] = useState(null);
  const [electiveStart, setElectiveStart] = useState("");
  const [electiveEnd, setElectiveEnd] = useState("");
  const [windowIsOpen, setWindowIsOpen] = useState(true);
  const [windowRegistrationLocked, setWindowRegistrationLocked] = useState(false);

  // Create Course Modal
  const [showCourseModal, setShowCourseModal] = useState(false);
  const [newCourse, setNewCourse] = useState({
    code: "",
    title: "",
    department_id: 1,
    course_type: "CORE",
    credits: 3,
    capacity: 60,
  });

  const loadAllData = useCallback(async () => {
    setLoading(true);
    setFeedback(null);
    setIsMaintenance(false);
    try {
      const [semRes, schRes, deptRes, progRes, crsRes] = await Promise.all([
        apiRequest("/api/academics/semesters"),
        apiRequest("/api/academics/schools"),
        apiRequest("/api/academics/departments"),
        apiRequest("/api/academics/programs"),
        apiRequest("/api/academics/courses"),
      ]);

      setSemesters(semRes?.semesters || []);
      setSchools(schRes?.schools || []);
      setDepartments(deptRes?.departments || []);
      setPrograms(progRes?.programs || []);
      setCourses(crsRes?.courses || []);
    } catch (err) {
      if (err.status === 503 || err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setFeedback({ type: "error", message: err.message || "Failed to load academic records." });
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAllData();
  }, [loadAllData]);

  // Activate Semester
  const handleActivateSemester = async (semesterId, code) => {
    if (!window.confirm(`Activate semester ${code}? This will transition academic timetables and attendance registers.`)) {
      return;
    }
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/academics/semesters/${semesterId}/activate`, { method: "POST" });
      setFeedback({ type: "success", message: `Semester ${code} activated successfully.` });
      await loadAllData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to activate semester." });
    } finally {
      setActionLoading(false);
    }
  };

  // Elective Window Update
  const handleUpdateElectiveWindow = async (e) => {
    e.preventDefault();
    if (!selectedSemForWindow) return;
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/academics/semesters/${selectedSemForWindow.id}/elective-window`, {
        method: "PATCH",
        body: {
          elective_window_open: windowIsOpen,
          elective_window_start: electiveStart || undefined,
          elective_window_end: electiveEnd || undefined,
          registration_locked: windowRegistrationLocked,
        },
      });
      setFeedback({
        type: "success",
        message: `Elective window for ${selectedSemForWindow.code} updated to ${windowIsOpen ? "OPEN" : "CLOSED"} (Registrations ${windowRegistrationLocked ? "LOCKED" : "UNLOCKED"}).`,
      });
      window.dispatchEvent(new CustomEvent("mais:enrollment-changed", { detail: { semesterId: selectedSemForWindow.id } }));
      try { localStorage.setItem("mais:enrollment-changed", String(Date.now())); } catch {}
      setSelectedSemForWindow(null);
      await loadAllData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to update elective window." });
    } finally {
      setActionLoading(false);
    }
  };

  // Toggle Semester Registration Lock
  const handleToggleRegistrationLock = async (sem) => {
    const nextLocked = !sem.registration_locked;
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/academics/semesters/${sem.id}/registration-lock`, {
        method: "PATCH",
        body: { registration_locked: nextLocked },
      });
      setFeedback({
        type: "success",
        message: `Course registrations for ${sem.code} ${nextLocked ? "LOCKED" : "UNLOCKED"}.`,
      });
      window.dispatchEvent(new CustomEvent("mais:enrollment-changed", { detail: { semesterId: sem.id } }));
      try { localStorage.setItem("mais:enrollment-changed", String(Date.now())); } catch {}
      await loadAllData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to toggle registration lock." });
    } finally {
      setActionLoading(false);
    }
  };

  // Rollover / Batch Promotion
  const handleExecuteRollover = async () => {
    setActionLoading(true);
    setShowRolloverModal(false);
    setFeedback(null);
    try {
      const res = await apiRequest("/api/academics/semesters/rollover", { method: "POST" });
      setFeedback({
        type: "success",
        message: `Semester rollover executed! Promoted: ${res.promoted_count || 0} students. Graduated: ${res.graduated_count || 0}.`,
      });
      await loadAllData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Rollover failed." });
    } finally {
      setActionLoading(false);
    }
  };

  // Toggle Course Archival
  const handleToggleArchiveCourse = async (course) => {
    const newArchived = !course.is_archived;
    setFeedback(null);
    try {
      await apiRequest(`/api/academics/courses/${course.id}`, {
        method: "PATCH",
        body: { is_archived: newArchived },
      });
      setFeedback({
        type: "success",
        message: `Course ${course.code} ${newArchived ? "archived" : "unarchived"}.`,
      });
      await loadAllData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to update course status." });
    }
  };

  // Add Course
  const handleCreateCourse = async (e) => {
    e.preventDefault();
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest("/api/academics/courses", {
        method: "POST",
        body: {
          code: newCourse.code.trim().toUpperCase(),
          title: newCourse.title.trim(),
          department_id: parseInt(newCourse.department_id, 10),
          course_type: newCourse.course_type,
          credits: parseInt(newCourse.credits, 10),
          capacity: parseInt(newCourse.capacity, 10),
        },
      });
      setFeedback({ type: "success", message: `Course ${newCourse.code} created successfully.` });
      setShowCourseModal(false);
      setNewCourse({ code: "", title: "", department_id: 1, course_type: "CORE", credits: 3, capacity: 60 });
      await loadAllData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to create course." });
    } finally {
      setActionLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Institutional Programs & Governance...</p>
      </div>
    );
  }

  if (isMaintenance) {
    return <ModuleUnavailable module="Academics" onRetry={loadAllData} />;
  }

  return (
    <div className="space-y-6">
      {/* ── HEADER ──────────────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <GraduationCap className="w-5 h-5 text-indigo-400" />
            Curriculum, Academic Structure & Governance
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Administer institutional hierarchy, degree programs, curriculum catalog, and semester rollover.
          </p>
        </div>

        {/* Section Navigation Tabs */}
        <div className="flex flex-wrap gap-1.5 bg-slate-800/80 p-1.5 rounded-xl border border-slate-700/60">
          {[
            { id: "semesters", label: "Semester Governance", icon: Calendar },
            { id: "programs", label: "Degree Programs", icon: GraduationCap },
            { id: "courses", label: "Course Catalog", icon: BookOpen },
            { id: "schools", label: "Schools & Depts", icon: Building2 },
          ].map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveSection(tab.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  activeSection === tab.id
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

      {/* ── FEEDBACK ALERT ──────────────────────────────────────────────── */}
      {feedback && (
        <div className={`p-4 rounded-xl border text-xs flex items-center justify-between ${
          feedback.type === "success"
            ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-300"
            : "bg-rose-500/10 border-rose-500/20 text-rose-300"
        }`}>
          <div className="flex items-center gap-2">
            {feedback.type === "success" ? <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" /> : <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />}
            <span>{feedback.message}</span>
          </div>
          <button onClick={() => setFeedback(null)} className="text-slate-400 hover:text-white">&times;</button>
        </div>
      )}

      {/* ── 1. SEMESTER GOVERNANCE SECTION ───────────────────────────────── */}
      {activeSection === "semesters" && (
        <div className="space-y-6">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <Calendar className="w-4 h-4 text-indigo-400" />
                  Academic Semesters & Term Management
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Control active term switching, configure elective registration windows, or trigger cohort batch rollover.
                </p>
              </div>

              <button
                onClick={() => setShowRolloverModal(true)}
                disabled={actionLoading}
                className="px-4 py-2 bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs font-bold transition flex items-center gap-2 shadow-lg shadow-rose-600/20 self-start sm:self-auto"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Execute Semester Rollover
              </button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                    <th className="py-3 px-4 font-semibold">Semester Code</th>
                    <th className="py-3 px-4 font-semibold">Academic Year</th>
                    <th className="py-3 px-4 font-semibold">Term Dates</th>
                    <th className="py-3 px-4 font-semibold text-center">Status</th>
                    <th className="py-3 px-4 font-semibold text-center">Elective Window</th>
                    <th className="py-3 px-4 font-semibold text-center">Registrations</th>
                    <th className="py-3 px-4 font-semibold text-right">Governance Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {semesters.map((sem) => (
                    <tr key={sem.id} className="hover:bg-slate-800/30 transition">
                      <td className="py-3 px-4 font-mono font-bold text-indigo-400">
                        {sem.code}
                      </td>
                      <td className="py-3 px-4 text-slate-200">
                        {sem.academic_year || "2026–2027"}
                      </td>
                      <td className="py-3 px-4 text-slate-400">
                        {sem.start_date} &ndash; {sem.end_date}
                      </td>
                      <td className="py-3 px-4 text-center">
                        <StatusBadge status={sem.is_active ? "ACTIVE" : "INACTIVE"} />
                      </td>
                      <td className="py-3 px-4 text-center">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                          sem.elective_window_open
                            ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                            : "bg-slate-800 text-slate-400 border border-slate-700"
                        }`}>
                          {sem.elective_window_open ? "OPEN" : "CLOSED"}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-center">
                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold ${
                          sem.registration_locked
                            ? "bg-rose-500/10 text-rose-300 border border-rose-500/30"
                            : "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                        }`}>
                          {sem.registration_locked ? <Lock className="w-2.5 h-2.5" /> : <Unlock className="w-2.5 h-2.5" />}
                          {sem.registration_locked ? "LOCKED" : "UNLOCKED"}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right">
                        <div className="flex items-center justify-end gap-2">
                          {!sem.is_active && (
                            <button
                              onClick={() => handleActivateSemester(sem.id, sem.code)}
                              disabled={actionLoading}
                              className="px-2.5 py-1 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg text-[11px] font-semibold transition"
                            >
                              Activate
                            </button>
                          )}
                          <button
                            onClick={() => handleToggleRegistrationLock(sem)}
                            disabled={actionLoading}
                            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition ${
                              sem.registration_locked
                                ? "bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 border-emerald-500/30"
                                : "bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border-rose-500/30"
                            }`}
                          >
                            {sem.registration_locked ? <Unlock className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
                            {sem.registration_locked ? "Unlock Registrations" : "Lock Registrations"}
                          </button>
                          <button
                            onClick={() => {
                              setSelectedSemForWindow(sem);
                              setWindowIsOpen(sem.elective_window_open);
                              setWindowRegistrationLocked(Boolean(sem.registration_locked));
                              setElectiveStart(sem.elective_window_start || "");
                              setElectiveEnd(sem.elective_window_end || "");
                            }}
                            className="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-slate-700 rounded-lg text-[11px] font-semibold transition"
                          >
                            Elective Window
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ── 2. DEGREE PROGRAMS SECTION ───────────────────────────────────── */}
      {activeSection === "programs" && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <GraduationCap className="w-4 h-4 text-indigo-400" />
                Undergraduate & Postgraduate Degree Programs
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">Approved academic programs with graduation credit requirements.</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {programs.map((p) => (
              <div key={p.id} className="p-5 rounded-xl bg-slate-800/40 border border-slate-800 flex flex-col justify-between">
                <div>
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <span className="font-mono text-xs font-bold text-indigo-400 uppercase">{p.code}</span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-800 text-slate-300 border border-slate-700">
                      {p.degree_level || p.level || "UG"}
                    </span>
                  </div>
                  <h3 className="text-sm font-bold text-white mb-1">{p.name}</h3>
                  <div className="flex items-center gap-2 text-xs text-slate-400 my-2">
                    <span className="px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 text-[10px] font-semibold">
                      {p.core_count || (p.compulsory_courses ? p.compulsory_courses.length : 3)} Mandatory Core
                    </span>
                    <span className="px-2 py-0.5 rounded bg-indigo-500/10 text-indigo-300 border border-indigo-500/20 text-[10px] font-semibold">
                      {p.course_count || 5} Total Subjects
                    </span>
                  </div>

                  {/* Compulsory Core Courses Preview with Room Numbers */}
                  {p.compulsory_courses && p.compulsory_courses.length > 0 && (
                    <div className="mt-3 pt-2.5 border-t border-slate-800/80 space-y-1">
                      <span className="text-[10px] uppercase font-bold text-slate-400 block tracking-wider">
                        Compulsory Core (3 Subjects):
                      </span>
                      {p.compulsory_courses.map((cc) => (
                        <div key={cc.code} className="text-[11px] flex items-center justify-between text-slate-300">
                          <span className="font-mono text-indigo-300 font-semibold">{cc.code}</span>
                          <span className="truncate max-w-[140px] text-slate-400">{cc.title}</span>
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-900 border border-slate-800 text-slate-300">
                            {cc.room_number || cc.default_room_number || "Room"}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="pt-3 mt-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
                  <span>Duration: {p.duration_years || p.duration_semesters / 2 || 3} Years</span>
                  <span className="font-bold text-slate-200">Required Credits: {p.total_credits_required || 120}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── 3. COURSE CATALOG SECTION ────────────────────────────────────── */}
      {activeSection === "courses" && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <BookOpen className="w-4 h-4 text-indigo-400" />
                Master Curriculum & Course Catalog
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">Core and elective subjects with capacity rules, attached degree, and campus rooms.</p>
            </div>

            <button
              onClick={() => setShowCourseModal(true)}
              className="px-3.5 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5 shadow"
            >
              <PlusCircle className="w-3.5 h-3.5" />
              Add Course
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Course Code</th>
                  <th className="py-3 px-4 font-semibold">Subject Title</th>
                  <th className="py-3 px-4 font-semibold">Type</th>
                  <th className="py-3 px-4 font-semibold">Assigned Room</th>
                  <th className="py-3 px-4 font-semibold text-center">Credits</th>
                  <th className="py-3 px-4 font-semibold text-center">Capacity</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Archival Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {courses.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-4 font-mono font-bold text-indigo-400">
                      {c.code}
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-100">
                      {c.title}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge status={c.course_type} />
                    </td>
                    <td className="py-3 px-4">
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-semibold bg-slate-800 text-indigo-300 border border-slate-700">
                        <Building2 className="w-3 h-3 text-indigo-400" />
                        {c.room_number || c.default_room_number || "TBA"} ({c.building || "Campus"})
                      </span>
                    </td>
                    <td className="py-3 px-4 text-center font-bold text-slate-300">
                      {c.credits}
                    </td>
                    <td className="py-3 px-4 text-center font-mono text-slate-300">
                      {c.capacity || 60}
                    </td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        c.is_archived
                          ? "bg-slate-800 text-slate-500 border border-slate-700"
                          : "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
                      }`}>
                        {c.is_archived ? "ARCHIVED" : "ACTIVE"}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => handleToggleArchiveCourse(c)}
                        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition ${
                          c.is_archived
                            ? "bg-slate-800 text-slate-300 hover:text-white border-slate-700"
                            : "bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 border border-amber-500/30"
                        }`}
                      >
                        <Archive className="w-3 h-3" />
                        {c.is_archived ? "Restore" : "Archive"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ── 4. SCHOOLS & DEPTS SECTION ───────────────────────────────────── */}
      {activeSection === "schools" && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Building2 className="w-4 h-4 text-indigo-400" />
            Academic Schools & Department Divisions
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {schools.map((sch) => (
              <div key={sch.id} className="p-5 rounded-xl bg-slate-800/40 border border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-white">{sch.name}</h3>
                  <span className="font-mono text-xs text-indigo-400 font-bold">{sch.code}</span>
                </div>

                <div className="space-y-1.5 pt-2 border-t border-slate-800">
                  <span className="text-[10px] uppercase tracking-wider text-slate-400 font-semibold block">
                    Departments:
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {departments
                      .filter((d) => d.school_id === sch.id)
                      .map((d) => (
                        <span key={d.id} className="px-2.5 py-1 rounded-lg bg-slate-800 text-slate-200 text-xs border border-slate-700">
                          {d.name} ({d.code})
                        </span>
                      ))}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── MODAL: ELECTIVE WINDOW UPDATE ────────────────────────────────── */}
      {selectedSemForWindow && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setSelectedSemForWindow(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1">
              Elective Add/Drop Window &bull; {selectedSemForWindow.code}
            </h3>
            <p className="text-xs text-slate-400 mb-4">Control open registration period for student optional electives.</p>

            <form onSubmit={handleUpdateElectiveWindow} className="space-y-4">
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-800 border border-slate-700">
                <span className="text-xs font-semibold text-slate-200">Window Status</span>
                <button
                  type="button"
                  onClick={() => setWindowIsOpen(!windowIsOpen)}
                  className={`px-3 py-1 rounded-lg text-xs font-bold transition ${
                    windowIsOpen ? "bg-emerald-600 text-white" : "bg-slate-700 text-slate-400"
                  }`}
                >
                  {windowIsOpen ? "OPEN" : "CLOSED"}
                </button>
              </div>

              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-800 border border-slate-700">
                <div>
                  <span className="text-xs font-semibold text-slate-200 block">Registration Lock</span>
                  <span className="text-[10px] text-slate-400">Blocks student add/drop changes when locked</span>
                </div>
                <button
                  type="button"
                  onClick={() => setWindowRegistrationLocked(!windowRegistrationLocked)}
                  className={`inline-flex items-center gap-1 px-3 py-1 rounded-lg text-xs font-bold transition ${
                    windowRegistrationLocked ? "bg-rose-600 text-white" : "bg-emerald-600 text-white"
                  }`}
                >
                  {windowRegistrationLocked ? <Lock className="w-3 h-3" /> : <Unlock className="w-3 h-3" />}
                  {windowRegistrationLocked ? "LOCKED" : "UNLOCKED"}
                </button>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Start Date/Time
                </label>
                <input
                  type="datetime-local"
                  value={electiveStart}
                  onChange={(e) => setElectiveStart(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  End Date/Time
                </label>
                <input
                  type="datetime-local"
                  value={electiveEnd}
                  onChange={(e) => setElectiveEnd(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                />
              </div>

              <button
                type="submit"
                disabled={actionLoading}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
              >
                Save Window Configuration
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: CREATE COURSE ─────────────────────────────────────────── */}
      {showCourseModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setShowCourseModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-4">Add Course to Curriculum</h3>

            <form onSubmit={handleCreateCourse} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Course Code *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. CS301"
                  value={newCourse.code}
                  onChange={(e) => setNewCourse({ ...newCourse, code: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono uppercase"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Course Title *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Cloud Computing Architecture"
                  value={newCourse.title}
                  onChange={(e) => setNewCourse({ ...newCourse, title: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Course Type *
                  </label>
                  <select
                    value={newCourse.course_type}
                    onChange={(e) => setNewCourse({ ...newCourse, course_type: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                  >
                    <option value="CORE">CORE</option>
                    <option value="ELECTIVE">ELECTIVE</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Department *
                  </label>
                  <select
                    value={newCourse.department_id}
                    onChange={(e) => setNewCourse({ ...newCourse, department_id: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                  >
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Credits *
                  </label>
                  <input
                    type="number"
                    min="1"
                    max="10"
                    required
                    value={newCourse.credits}
                    onChange={(e) => setNewCourse({ ...newCourse, credits: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Max Capacity *
                  </label>
                  <input
                    type="number"
                    min="1"
                    required
                    value={newCourse.capacity}
                    onChange={(e) => setNewCourse({ ...newCourse, capacity: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={actionLoading}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
              >
                Save Course
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: ROLLOVER CONFIRMATION ─────────────────────────────────── */}
      {showRolloverModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative text-center">
            <div className="w-12 h-12 rounded-full bg-rose-500/20 text-rose-400 flex items-center justify-center mx-auto mb-3 border border-rose-500/30">
              <RefreshCw className="w-6 h-6" />
            </div>

            <h3 className="text-base font-bold text-white mb-2">Execute Batch Promotion Rollover</h3>
            <p className="text-xs text-slate-300 leading-relaxed mb-6">
              This operational pipeline advances all active students to their subsequent semester, sets graduating cohorts to ALUMNI, and archives active term enrollments.
              This action is logged to the SHA-256 tamper-evident audit ledger.
            </p>

            <div className="flex gap-3">
              <button
                onClick={() => setShowRolloverModal(false)}
                className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
              >
                Cancel
              </button>
              <button
                onClick={handleExecuteRollover}
                className="flex-1 py-2.5 bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs font-bold transition shadow-lg shadow-rose-600/30"
              >
                Confirm Rollover
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
