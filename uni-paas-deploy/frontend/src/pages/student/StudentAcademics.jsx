/**
 * frontend/src/pages/student/StudentAcademics.jsx
 * Student Portal - Tab 2: Academics
 * Features: Enrolled courses list, faculty info, syllabus PDF download,
 * and live atomic elective add/drop module.
 */
import React, { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import {
  BookOpen, Download, User, Mail, Building, PlusCircle,
  MinusCircle, AlertCircle, CheckCircle2, Clock, Info, RefreshCw, Lock, Calendar
} from "lucide-react";
import { apiRequest, downloadPdf } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function StudentAcademics() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);
  const [selectedSemesterId, setSelectedSemesterId] = useState("");

  // Action states
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState(null); // { type: 'success' | 'error', message: '' }
  const [downloadingCourse, setDownloadingCourse] = useState(null);

  const loadCourses = useCallback(async (semIdOverride) => {
    setLoading(true);
    setError(null);
    setIsMaintenance(false);
    try {
      const targetSem = semIdOverride !== undefined ? semIdOverride : selectedSemesterId;
      const qs = targetSem ? `?semester_id=${encodeURIComponent(targetSem)}` : "";
      const res = await apiRequest(`/api/academics/student/courses${qs}`);
      if (!targetSem && res?.active_semester?.id && res?.registration_semester?.id !== res.active_semester.id) {
        const activeId = String(res.active_semester.id);
        setSelectedSemesterId(activeId);
        const activeRes = await apiRequest(`/api/academics/student/courses?semester_id=${encodeURIComponent(activeId)}`);
        setData(activeRes);
      } else {
        if (!targetSem && res?.registration_semester?.id) {
          setSelectedSemesterId(String(res.registration_semester.id));
        }
        setData(res);
      }
    } catch (err) {
      if (err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setError(err.message || "Failed to load academic courses.");
      }
    } finally {
      setLoading(false);
    }
  }, [selectedSemesterId]);

  useEffect(() => {
    loadCourses();
  }, [loadCourses]);

  useEffect(() => {
    const refresh = () => loadCourses();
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
  }, [loadCourses]);

  const handleDownloadSyllabus = async (course) => {
    const courseId = course.course_id || course.id || course.allocation_id;
    const url = course.syllabus_url || `/api/academics/syllabi/${courseId}`;
    const filename = `${course.course_code || course.code}_syllabus.pdf`;
    setDownloadingCourse(course.course_code);
    setFeedback(null);
    try {
      await downloadPdf(url, filename);
    } catch (err) {
      setFeedback({
        type: "error",
        message: err.message || `Syllabus for ${course.course_code} is currently not available.`,
      });
    } finally {
      setDownloadingCourse(null);
    }
  };

  const handleEnrollElective = async (allocationId, courseTitle) => {
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest("/api/academics/student/enroll", {
        method: "POST",
        body: { allocation_id: allocationId },
      });
      setFeedback({
        type: "success",
        message: `Successfully enrolled in ${courseTitle}! Your calendar has been updated.`,
        showCalendarLink: true,
      });
      const semId = selectedSemesterId || data?.registration_semester?.id || "";
      window.dispatchEvent(new CustomEvent("mais:enrollment-changed", { detail: { semesterId: semId, allocationId } }));
      try { localStorage.setItem("mais:enrollment-changed", String(Date.now())); } catch {}
      await loadCourses();
    } catch (err) {
      setFeedback({
        type: "error",
        message: err.message || "Failed to enroll in elective course.",
      });
    } finally {
      setActionLoading(false);
    }
  };

  const handleDropElective = async (allocationId, courseTitle) => {
    if (!window.confirm(`Are you sure you want to drop ${courseTitle}? This action is immediate.`)) {
      return;
    }
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest("/api/academics/student/drop", {
        method: "POST",
        body: { allocation_id: allocationId },
      });
      setFeedback({
        type: "success",
        message: `Successfully dropped ${courseTitle}. Your calendar has been updated.`,
        showCalendarLink: true,
      });
      const semId = selectedSemesterId || data?.registration_semester?.id || "";
      window.dispatchEvent(new CustomEvent("mais:enrollment-changed", { detail: { semesterId: semId, allocationId } }));
      try { localStorage.setItem("mais:enrollment-changed", String(Date.now())); } catch {}
      await loadCourses();
    } catch (err) {
      setFeedback({
        type: "error",
        message: err.message || "Failed to drop elective course.",
      });
    } finally {
      setActionLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Enrolled Courses & Electives...</p>
      </div>
    );
  }

  if (isMaintenance) {
    return <ModuleUnavailable module="Academics" onRetry={loadCourses} />;
  }

  if (error) {
    return (
      <div className="p-6 bg-rose-500/10 border border-rose-500/20 rounded-2xl text-rose-300 text-sm max-w-xl mx-auto my-8 text-center">
        <AlertCircle className="w-8 h-8 text-rose-400 mx-auto mb-2" />
        <p className="font-semibold">{error}</p>
        <button
          onClick={loadCourses}
          className="mt-4 px-4 py-2 bg-rose-600 hover:bg-rose-500 text-white rounded-lg text-xs font-semibold transition"
        >
          Try Again
        </button>
      </div>
    );
  }

  const {
    enrolled_courses = [],
    available_electives = [],
    elective_window_open = false,
    registration_locked = false,
    active_semester = null,
    registration_semester = null,
    semesters = [],
    enrolled_semester_counts = {},
  } = data || {};
  const currentSemester = registration_semester || active_semester;
  const currentSemesterId = currentSemester?.id ? String(currentSemester.id) : (selectedSemesterId || "");
  const displayedCourses = currentSemesterId
    ? enrolled_courses.filter((c) => !c.semester_id || String(c.semester_id) === currentSemesterId)
    : enrolled_courses;
  const coreCourses = displayedCourses.filter((c) => c.is_compulsory || c.course_type === "CORE");
  const electiveCourses = displayedCourses.filter((c) => !c.is_compulsory && c.course_type !== "CORE");
  const totalCredits = displayedCourses.reduce((sum, c) => sum + (c.credits || 0), 0);
  const isSelectableMaxReached = electiveCourses.length >= 2;
  const isMaxSubjectsReached = displayedCourses.length >= 5 || isSelectableMaxReached;
  const canModifyRegistrations = Boolean(elective_window_open && !registration_locked);
  const otherOpenSemester = semesters.find(
    (s) => String(s.id) !== currentSemesterId && s.elective_window_open && !s.registration_locked
  );

  return (
    <div className="space-y-6">
      {/* ── HEADER SUMMARY ──────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <BookOpen className="w-5 h-5 text-indigo-400" />
            Curriculum & Course Allocations
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Registered courses, allocated faculty members, and downloadable syllabi.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <Link
            to={`/student/calendar${currentSemesterId ? `?semester_id=${currentSemesterId}` : ""}`}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-600/20 hover:bg-indigo-600/30 text-indigo-300 border border-indigo-500/30 text-xs font-semibold transition"
          >
            <Calendar className="w-3.5 h-3.5" />
            <span>My Calendar</span>
          </Link>
          <div className="bg-slate-800/80 border border-slate-700/60 px-4 py-2 rounded-xl text-right">
            <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">Total Credits</span>
            <span className="text-lg font-black text-indigo-400">{totalCredits}</span>
          </div>
          <div className="bg-slate-800/80 border border-slate-700/60 px-4 py-2 rounded-xl text-right">
            <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">Enrolled Courses</span>
            <span className="text-lg font-black text-white">{displayedCourses.length}</span>
          </div>
        </div>
      </div>

      {/* ── SEMESTER SCOPE SELECTOR ─────────────────────────────────────── */}
      {semesters.length > 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 shadow-xl flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs font-semibold text-slate-300 flex items-center gap-2">
            <Clock className="w-4 h-4 text-indigo-400" />
            <span>Semester Scope:</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {semesters.map((s) => {
              const isSelected = String(s.id) === currentSemesterId;
              const cnt = enrolled_semester_counts[String(s.id)]?.total || 0;
              const isOpen = Boolean(s.elective_window_open && !s.registration_locked);
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setSelectedSemesterId(String(s.id))}
                  className={`flex items-center gap-2 px-3 py-1.5 rounded-xl text-xs font-semibold border transition ${
                    isSelected
                      ? "bg-indigo-600 text-white border-indigo-500 shadow"
                      : "bg-slate-800/60 text-slate-300 border-slate-700 hover:bg-slate-800"
                  }`}
                >
                  <span className="font-mono">{s.code}</span>
                  {s.is_active && (
                    <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-emerald-500/20 text-emerald-300">ACTIVE</span>
                  )}
                  {s.registration_locked ? (
                    <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-bold bg-rose-500/20 text-rose-300">
                      <Lock className="w-2.5 h-2.5" /> LOCKED
                    </span>
                  ) : isOpen ? (
                    <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-emerald-500/20 text-emerald-300">OPEN</span>
                  ) : null}
                  <span className="text-[10px] opacity-80">({cnt})</span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* ── INLINE FEEDBACK BANNER ───────────────────────────────────────── */}
      {feedback && (
        <div
          className={`p-4 rounded-xl border flex items-center justify-between gap-3 text-xs animate-fadeIn ${
            feedback.type === "success"
              ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
              : "bg-rose-500/10 border-rose-500/30 text-rose-300"
          }`}
        >
          <div className="flex items-center gap-2">
            {feedback.type === "success" ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            ) : (
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
            )}
            <span>{feedback.message}</span>
            {feedback.showCalendarLink && (
              <Link
                to={`/student/calendar${currentSemesterId ? `?semester_id=${currentSemesterId}` : ""}`}
                className="ml-2 underline font-semibold text-emerald-200 hover:text-white"
              >
                View Updated Calendar &rarr;
              </Link>
            )}
          </div>
          <button
            onClick={() => setFeedback(null)}
            className="text-slate-400 hover:text-white text-sm px-1"
          >
            &times;
          </button>
        </div>
      )}

      {/* ── SECTION A: COMPULSORY CORE SUBJECTS (3/3 MANDATORY) ─────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
        <div className="p-5 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-emerald-400" />
              Section A: Compulsory Core Subjects (Mandatory &bull; Locked)
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              3 mandatory core curriculum subjects automatically assigned to your study program.
            </p>
          </div>
          <span className="px-2.5 py-1 rounded-full text-xs font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
            {coreCourses.length}/3 Mandatory
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                <th className="py-3 px-4 font-semibold">Course Code</th>
                <th className="py-3 px-4 font-semibold">Course Title</th>
                <th className="py-3 px-4 font-semibold">Assigned Room</th>
                <th className="py-3 px-4 font-semibold text-center">Credits</th>
                <th className="py-3 px-4 font-semibold">Faculty in Charge</th>
                <th className="py-3 px-4 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {coreCourses.length === 0 ? (
                <tr>
                  <td colSpan="6" className="py-6 text-center text-slate-500 italic">
                    No compulsory core subjects assigned for {currentSemester?.code || "this semester"}.
                  </td>
                </tr>
              ) : (
                coreCourses.map((course, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/30 transition">
                    <td className="py-3.5 px-4 font-mono font-bold text-emerald-400">
                      {course.course_code}
                    </td>
                    <td className="py-3.5 px-4 font-medium text-slate-100 max-w-xs">
                      {course.course_title}
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-semibold bg-slate-800 text-indigo-300 border border-slate-700">
                        <Building className="w-3 h-3 text-indigo-400" />
                        {course.room_number || "TBA"} ({course.building || "TUKE"})
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-center font-bold text-slate-300">
                      {course.credits}
                    </td>
                    <td className="py-3.5 px-4 text-slate-300">
                      <div className="flex flex-col">
                        <span className="font-semibold text-slate-200">{course.lecturer_name || "Faculty Assigned"}</span>
                        {course.lecturer_email && (
                          <span className="text-[10px] text-slate-500 font-mono">{course.lecturer_email}</span>
                        )}
                      </div>
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => handleDownloadSyllabus(course)}
                          disabled={downloadingCourse === course.course_code}
                          title="Download Official Syllabus PDF"
                          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 hover:text-white border border-slate-700 transition disabled:opacity-50 text-[11px] font-medium"
                        >
                          <Download className="w-3.5 h-3.5" />
                          {downloadingCourse === course.course_code ? "Downloading..." : "Syllabus"}
                        </button>
                        <span className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-800/60 text-slate-500 text-[10px] font-medium border border-slate-800">
                          Locked Core
                        </span>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── SECTION B: SELECTABLE ELECTIVES (MAX 2 COURSES) ────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
        <div className="p-5 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-indigo-400" />
              Section B: Selectable Courses (Electives & Open Electives &bull; Max 2)
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Selectable subjects chosen by student (maximum 2 courses = 40 credits allowed in addition to 3 core subjects).
            </p>
          </div>
          <span className="px-2.5 py-1 rounded-full text-xs font-bold bg-indigo-500/10 text-indigo-400 border border-indigo-500/30">
            {electiveCourses.length}/2 Selected
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                <th className="py-3 px-4 font-semibold">Course Code</th>
                <th className="py-3 px-4 font-semibold">Course Title</th>
                <th className="py-3 px-4 font-semibold">Assigned Room</th>
                <th className="py-3 px-4 font-semibold text-center">Credits</th>
                <th className="py-3 px-4 font-semibold">Faculty in Charge</th>
                <th className="py-3 px-4 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {electiveCourses.length === 0 ? (
                <tr>
                  <td colSpan="6" className="py-8 text-center text-slate-500 italic">
                    No selectable courses enrolled yet. Browse available electives below (maximum 2).
                  </td>
                </tr>
              ) : (
                electiveCourses.map((course, idx) => (
                    <tr key={idx} className="hover:bg-slate-800/30 transition">
                      <td className="py-3.5 px-4 font-mono font-bold text-indigo-400">
                        {course.course_code}
                      </td>
                      <td className="py-3.5 px-4 font-medium text-slate-100 max-w-xs">
                        {course.course_title}
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-semibold bg-slate-800 text-indigo-300 border border-slate-700">
                          <Building className="w-3 h-3 text-indigo-400" />
                          {course.room_number || "TBA"} ({course.building || "TUKE"})
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-center font-bold text-slate-300">
                        {course.credits}
                      </td>
                      <td className="py-3.5 px-4 text-slate-300">
                        <div className="flex flex-col">
                          <span className="font-semibold text-slate-200">{course.lecturer_name || "Faculty Assigned"}</span>
                          {course.lecturer_email && (
                            <span className="text-[10px] text-slate-500 font-mono">{course.lecturer_email}</span>
                          )}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <div className="flex items-center justify-end gap-2">
                          <button
                            onClick={() => handleDownloadSyllabus(course)}
                            disabled={downloadingCourse === course.course_code}
                            title="Download Official Syllabus PDF"
                            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 hover:text-white border border-slate-700 transition disabled:opacity-50 text-[11px] font-medium"
                          >
                            <Download className="w-3.5 h-3.5" />
                            {downloadingCourse === course.course_code ? "Downloading..." : "Syllabus"}
                          </button>

                          {canModifyRegistrations && (
                            <button
                              onClick={() => handleDropElective(course.allocation_id, course.course_title)}
                              disabled={actionLoading}
                              title="Drop Elective Course"
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30 transition disabled:opacity-50 text-[11px] font-medium"
                            >
                              <MinusCircle className="w-3.5 h-3.5" />
                              Drop
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── ELECTIVE ADD/DROP PORTAL ─────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <Clock className="w-4 h-4 text-indigo-400" />
              Open Elective Enrollment Window {currentSemester?.code ? `• ${currentSemester.code}` : ""}
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Select optional elective subjects for your program within the designated change period.
            </p>
          </div>

          <div className="flex items-center gap-2">
            {registration_locked && (
              <span className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-semibold bg-rose-500/10 text-rose-300 border border-rose-500/30">
                <Lock className="w-3 h-3" />
                Locked by AO
              </span>
            )}
            <span
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold ${
                canModifyRegistrations
                  ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                  : "bg-slate-800 text-slate-400 border border-slate-700"
              }`}
            >
              <span className={`w-2 h-2 rounded-full ${canModifyRegistrations ? "bg-emerald-400 animate-pulse" : "bg-slate-500"}`} />
              {registration_locked ? "Registrations Locked" : canModifyRegistrations ? "Window Open" : "Window Closed"}
            </span>
          </div>
        </div>

        {!canModifyRegistrations ? (
          <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 text-slate-400 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              {registration_locked ? (
                <Lock className="w-5 h-5 text-rose-400 shrink-0" />
              ) : (
                <Info className="w-5 h-5 text-slate-500 shrink-0" />
              )}
              <p>
                {registration_locked
                  ? `Course registrations for ${currentSemester?.code || "this semester"} are locked by the Academic Office. No add/drop changes can be made unless unlocked by Academic Office.`
                  : `The Elective Add/Drop window for ${currentSemester?.code || "this semester"} is currently closed by the Office of Academic Affairs.`}
              </p>
            </div>
            {otherOpenSemester && (
              <button
                type="button"
                onClick={() => setSelectedSemesterId(String(otherOpenSemester.id))}
                className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shrink-0 transition"
              >
                Open {otherOpenSemester.code} Registration &rarr;
              </button>
            )}
          </div>
        ) : (
          <div>
            {isMaxSubjectsReached && (
              <div className="p-3.5 mb-4 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-300 text-xs flex items-center gap-2.5">
                <AlertCircle className="w-4 h-4 text-amber-400 shrink-0" />
                <p>
                  <strong>Semester Elective Limit Reached:</strong> You are currently enrolled in {electiveCourses.length}/2 selectable electives ({displayedCourses.length}/5 total subjects) in {currentSemester?.code || "this semester"}. To select a different elective, drop an existing elective first.
                </p>
              </div>
            )}
            {available_electives.length === 0 ? (
              <p className="text-xs text-slate-500 italic py-4">No additional elective slots available for registration.</p>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
                {available_electives.map((elec, idx) => (
                  <div
                    key={idx}
                    className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 hover:border-slate-700 transition flex flex-col justify-between"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2 mb-2">
                        <div>
                          <span className="font-mono text-xs font-bold text-indigo-400">{elec.course_code}</span>
                          <h4 className="text-sm font-semibold text-white">{elec.course_title}</h4>
                        </div>
                        <span className="text-[10px] px-2 py-0.5 rounded font-mono font-bold bg-indigo-500/10 text-indigo-300 border border-indigo-500/20">
                          {elec.credits} Credits
                        </span>
                      </div>

                      <div className="text-xs text-slate-400 space-y-1 my-3">
                        <div className="flex justify-between">
                          <span>Capacity:</span>
                          <span className={elec.is_full ? "text-rose-400 font-bold" : "text-slate-200"}>
                            {elec.enrolled_count}/{elec.capacity} {elec.is_full && "(Full)"}
                          </span>
                        </div>
                        {elec.prerequisite_code && (
                          <div className="flex justify-between text-[11px] text-amber-400">
                            <span>Prerequisite:</span>
                            <span>{elec.prerequisite_code}</span>
                          </div>
                        )}
                      </div>
                    </div>

                    <button
                      onClick={() => handleEnrollElective(elec.allocation_id, elec.course_title)}
                      disabled={actionLoading || elec.is_full || isMaxSubjectsReached}
                      className="w-full mt-2 py-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-lg text-xs font-semibold transition flex items-center justify-center gap-1.5 shadow"
                    >
                      <PlusCircle className="w-3.5 h-3.5" />
                      {elec.is_full ? "Capacity Reached" : isSelectableMaxReached ? "Elective Limit (2/2 Max)" : isMaxSubjectsReached ? "Semester Limit (5 Max)" : "Enroll in Course"}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
