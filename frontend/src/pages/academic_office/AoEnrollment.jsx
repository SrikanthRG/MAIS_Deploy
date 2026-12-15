/**
 * frontend/src/pages/academic_office/AoEnrollment.jsx
 * Academic Office Portal - Tab 2: Admissions, Allocations & Master Timetable
 * Features: Student standing manager, faculty course allocation,
 * conflict-checked master timetable grid, attendance exception unlock, and notices publisher.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  Calendar, Users, Clock, AlertTriangle, CheckCircle2,
  Lock, Unlock, PlusCircle, Trash2, Edit3, Bell, X, RefreshCw
} from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

const DAYS = [
  { code: "MON", label: "Monday" },
  { code: "TUE", label: "Tuesday" },
  { code: "WED", label: "Wednesday" },
  { code: "THU", label: "Thursday" },
  { code: "FRI", label: "Friday" },
  { code: "SAT", label: "Saturday" },
];

export default function AoEnrollment() {
  const [activeTab, setActiveTab] = useState("timetable"); // "timetable" | "students" | "allocations" | "unlock" | "notices"

  // Data states
  const [students, setStudents] = useState([]);
  const [allocations, setAllocations] = useState([]);
  const [timetableSlots, setTimetableSlots] = useState([]);
  const [courses, setCourses] = useState([]);
  const [semesters, setSemesters] = useState([]);
  const [rooms, setRooms] = useState([]);

  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);

  // Student Edit Modal
  const [editStudent, setEditStudent] = useState(null);
  const [studentForm, setStudentForm] = useState({
    current_semester: 1,
    academic_status: "ACTIVE",
    advisor_lecturer_id: "",
  });

  // Create Allocation Modal
  const [showAllocModal, setShowAllocModal] = useState(false);
  const [allocForm, setAllocForm] = useState({
    course_id: "",
    semester_id: "",
    lecturer_id: "",
    section: "A",
  });

  // Add Timetable Slot Modal & Conflict State
  const [showSlotModal, setShowSlotModal] = useState(false);
  const [slotForm, setSlotForm] = useState({
    allocation_id: "",
    day_of_week: "MON",
    room: "",
    slot_type: "LECTURE",
    start_time: "09:00",
    end_time: "10:00",
  });
  const [timetableConflict, setTimetableConflict] = useState(null);

  // Unlock Attendance Form
  const [unlockForm, setUnlockForm] = useState({
    allocation_id: "",
    session_date: new Date().toISOString().split("T")[0],
    hour_slot: 1,
    reason: "",
  });

  // Notice Form
  const [noticeForm, setNoticeForm] = useState({
    title: "",
    content: "",
    priority: "GENERAL",
    department_id: "",
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setFeedback(null);
    setIsMaintenance(false);
    try {
      const [stuRes, allocRes, ttRes, crsRes, semRes, rmRes] = await Promise.all([
        apiRequest("/api/academics/students"),
        apiRequest("/api/academics/allocations"),
        apiRequest("/api/academics/timetable/master"),
        apiRequest("/api/academics/courses"),
        apiRequest("/api/academics/semesters"),
        apiRequest("/api/academics/public/rooms", { skipAuthRedirect: true }).catch(() => ({ rooms: [] })),
      ]);
      setStudents(stuRes?.students || []);
      setAllocations(Array.isArray(allocRes) ? allocRes : (allocRes?.allocations || allocRes?.courses || []));
      setTimetableSlots(ttRes?.slots || []);
      setCourses(crsRes?.courses || []);
      setSemesters(semRes?.semesters || []);
      const roomList = rmRes?.rooms || [];
      setRooms(roomList);
      if (roomList.length > 0) {
        setSlotForm((prev) =>
          prev.room ? prev : { ...prev, room: roomList[0].room_code, classroom: roomList[0].room_code }
        );
      }
    } catch (err) {
      if (err.status === 503 || err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setFeedback({ type: "error", message: err.message || "Failed to load records." });
      }
    } finally {
      setLoading(false);
    }
  }, []);

  const lecturerOptions = React.useMemo(() => {
    const map = new Map();
    allocations.forEach((a) => {
      if (a.lecturer_id) {
        map.set(String(a.lecturer_id), a.lecturer_name || `Lecturer #${a.lecturer_id}`);
      }
    });
    return Array.from(map.entries())
      .map(([id, name]) => ({ id, name }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [allocations]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Edit Student Admission
  const handleSaveStudent = async (e) => {
    e.preventDefault();
    if (!editStudent) return;
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest(`/api/academics/students/${editStudent.id}/admission`, {
        method: "PATCH",
        body: {
          current_semester: parseInt(studentForm.current_semester, 10),
          academic_status: studentForm.academic_status,
          advisor_lecturer_id: studentForm.advisor_lecturer_id ? parseInt(studentForm.advisor_lecturer_id, 10) : undefined,
        },
      });
      setFeedback({ type: "success", message: `Student ${editStudent.roll_number} standing updated.` });
      setEditStudent(null);
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to update student." });
    } finally {
      setActionLoading(false);
    }
  };

  // Create Allocation
  const handleCreateAllocation = async (e) => {
    e.preventDefault();
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest("/api/academics/allocations", {
        method: "POST",
        body: {
          course_id: parseInt(allocForm.course_id, 10),
          semester_id: parseInt(allocForm.semester_id, 10),
          lecturer_id: parseInt(allocForm.lecturer_id, 10),
          section: allocForm.section.trim().toUpperCase(),
        },
      });
      setFeedback({ type: "success", message: "Course allocation created successfully." });
      setShowAllocModal(false);
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to create allocation." });
    } finally {
      setActionLoading(false);
    }
  };

  // Delete Allocation
  const handleDeleteAllocation = async (id) => {
    if (!window.confirm("Remove this faculty allocation? Timetable slots will also be revoked.")) return;
    try {
      await apiRequest(`/api/academics/allocations/${id}`, { method: "DELETE" });
      setFeedback({ type: "success", message: "Allocation removed." });
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to delete allocation." });
    }
  };

  // Add Timetable Slot with Conflict Handling
  const handleAddSlot = async (e) => {
    e.preventDefault();
    setActionLoading(true);
    setTimetableConflict(null);
    setFeedback(null);

    try {
      await apiRequest("/api/academics/timetable/slots", {
        method: "POST",
        body: {
          allocation_id: parseInt(slotForm.allocation_id, 10),
          day_of_week: slotForm.day_of_week,
          room: (slotForm.room || slotForm.classroom || "").trim(),
          slot_type: slotForm.slot_type === "THEORY" ? "LECTURE" : slotForm.slot_type,
          start_time: slotForm.start_time || "09:00",
          end_time: slotForm.end_time || "10:00",
        },
      });
      setFeedback({ type: "success", message: "Timetable slot scheduled successfully." });
      setShowSlotModal(false);
      await loadData();
    } catch (err) {
      if (err.status === 409 || err.code === "TIMETABLE_CONFLICT") {
        setTimetableConflict({
          conflict_type: err.details?.conflict_type || "SCHEDULE_CONFLICT",
          conflicting_slot: err.details?.conflicting_slot || null,
          message: err.message || "Conflict detected in timetable schedule.",
        });
      } else {
        setFeedback({ type: "error", message: err.message || "Failed to create slot." });
      }
    } finally {
      setActionLoading(false);
    }
  };

  // Delete Timetable Slot
  const handleDeleteSlot = async (id) => {
    if (!window.confirm("Delete this scheduled timetable slot?")) return;
    try {
      await apiRequest(`/api/academics/timetable/slots/${id}`, { method: "DELETE" });
      setFeedback({ type: "success", message: "Timetable slot deleted." });
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to delete slot." });
    }
  };

  // Attendance Exception Unlock
  const handleUnlockAttendance = async (e) => {
    e.preventDefault();
    setActionLoading(true);
    setFeedback(null);
    try {
      const res = await apiRequest("/api/academics/attendance/unlock", {
        method: "POST",
        body: {
          allocation_id: parseInt(unlockForm.allocation_id, 10),
          session_date: unlockForm.session_date,
          hour_slot: parseInt(unlockForm.hour_slot, 10),
          reason: unlockForm.reason.trim(),
        },
      });
      setFeedback({
        type: "success",
        message: `Unlocked ${res.unlocked_records || 0} attendance records for editing.`,
      });
      setUnlockForm({ allocation_id: "", session_date: new Date().toISOString().split("T")[0], hour_slot: 1, reason: "" });
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to unlock attendance session." });
    } finally {
      setActionLoading(false);
    }
  };

  // Publish Notice
  const handlePublishNotice = async (e) => {
    e.preventDefault();
    setActionLoading(true);
    setFeedback(null);
    try {
      await apiRequest("/api/academics/notices", {
        method: "POST",
        body: {
          title: noticeForm.title.trim(),
          content: noticeForm.content.trim(),
          priority: noticeForm.priority,
          department_id: noticeForm.department_id ? parseInt(noticeForm.department_id, 10) : undefined,
        },
      });
      setFeedback({ type: "success", message: "Official notice published to student & faculty dashboards." });
      setNoticeForm({ title: "", content: "", priority: "GENERAL", department_id: "" });
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to publish notice." });
    } finally {
      setActionLoading(false);
    }
  };

  // Toggle Registration Lock for a Semester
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
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to update registration lock." });
    } finally {
      setActionLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Academic Enrollment & Master Timetable...</p>
      </div>
    );
  }

  if (isMaintenance) {
    return <ModuleUnavailable module="Academics" onRetry={loadData} />;
  }

  return (
    <div className="space-y-6">
      {/* ── HEADER & TAB SELECTOR ───────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Calendar className="w-5 h-5 text-indigo-400" />
            Admissions, Allocations & Master Timetable
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Administer student standing, schedule conflict-checked timetable slots, and issue attendance unlock overrides.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 bg-slate-800/80 p-1.5 rounded-xl border border-slate-700/60">
          {[
            { id: "timetable", label: "Master Timetable", icon: Clock },
            { id: "students", label: "Student Standing", icon: Users },
            { id: "allocations", label: "Faculty Allocations", icon: Calendar },
            { id: "unlock", label: "Attendance Unlock", icon: Lock },
            { id: "notices", label: "Publish Notice", icon: Bell },
          ].map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  activeTab === tab.id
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

      {/* ── COURSE REGISTRATION LOCK CONTROL BAR ─────────────────────────── */}
      {semesters.length > 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 shadow-xl flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-indigo-600/15 border border-indigo-500/30 text-indigo-400 flex items-center justify-center shrink-0">
              <Lock className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-xs font-bold text-white uppercase tracking-wider">Course Registration Lock Control</h2>
              <p className="text-[11px] text-slate-400">Lock or unlock student elective add/drop registrations per semester.</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {semesters.map((sem) => (
              <div
                key={sem.id}
                className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-800/70 border border-slate-700/70 text-xs"
              >
                <span className="font-mono font-bold text-indigo-300">{sem.code}</span>
                {sem.is_active && (
                  <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-indigo-500/20 text-indigo-300">ACTIVE</span>
                )}
                <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold ${
                  sem.registration_locked
                    ? "bg-rose-500/15 text-rose-300 border border-rose-500/30"
                    : "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                }`}>
                  {sem.registration_locked ? "LOCKED" : "UNLOCKED"}
                </span>
                <button
                  type="button"
                  disabled={actionLoading}
                  onClick={() => handleToggleRegistrationLock(sem)}
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10px] font-semibold border transition ${
                    sem.registration_locked
                      ? "bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 border-emerald-500/30"
                      : "bg-rose-600/20 hover:bg-rose-600/30 text-rose-300 border-rose-500/30"
                  }`}
                >
                  {sem.registration_locked ? <Unlock className="w-2.5 h-2.5" /> : <Lock className="w-2.5 h-2.5" />}
                  {sem.registration_locked ? "Unlock" : "Lock"}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── 1. MASTER TIMETABLE GRID ─────────────────────────────────────── */}
      {activeTab === "timetable" && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <Clock className="w-4 h-4 text-indigo-400" />
                Conflict-Free Master Timetable Matrix
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">Automated room and faculty clash detection across weekly slots.</p>
            </div>

            <button
              onClick={() => {
                setShowSlotModal(true);
                setTimetableConflict(null);
              }}
              className="px-3.5 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5 shadow"
            >
              <PlusCircle className="w-3.5 h-3.5" />
              Schedule Slot
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {DAYS.map((dayObj) => {
              const daySlots = timetableSlots
                .filter((s) => (s.day_of_week || "").toUpperCase() === dayObj.code || (s.day_of_week || "").toUpperCase() === dayObj.label.toUpperCase())
                .sort((a, b) => (a.start_time || "").localeCompare(b.start_time || ""));

              return (
                <div key={dayObj.code} className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 flex flex-col">
                  <div className="flex items-center justify-between pb-2 mb-3 border-b border-slate-700/60">
                    <span className="font-bold text-xs text-white uppercase">{dayObj.label}</span>
                    <span className="text-[10px] text-slate-400">{daySlots.length} Slots</span>
                  </div>

                  {daySlots.length === 0 ? (
                    <p className="text-slate-500 text-[11px] italic py-6 text-center">No scheduled lectures.</p>
                  ) : (
                    <div className="space-y-2 flex-1">
                      {daySlots.map((slot) => (
                        <div
                          key={slot.id}
                          className="p-2.5 rounded-lg bg-slate-800/80 border border-slate-700 flex items-center justify-between text-xs group"
                        >
                          <div>
                            <div className="flex items-center gap-1.5">
                              <span className="font-mono font-bold text-indigo-400">{slot.start_time} - {slot.end_time}</span>
                              <span className="text-slate-300 font-semibold">{slot.course_code || `Alloc #${slot.allocation_id}`}</span>
                            </div>
                            <div className="text-[10px] text-slate-400 mt-0.5">
                              {(typeof slot.room === 'object' ? (slot.room?.name || slot.room?.room_number || slot.room?.room_code) : (slot.room || slot.classroom))} &bull; {slot.slot_type}
                            </div>
                          </div>

                          <button
                            onClick={() => handleDeleteSlot(slot.id)}
                            className="p-1.5 rounded text-slate-500 hover:text-rose-400 hover:bg-slate-700/50 transition opacity-0 group-hover:opacity-100"
                            title="Delete Slot"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* ── 2. STUDENT STANDING TAB ──────────────────────────────────────── */}
      {activeTab === "students" && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <Users className="w-4 h-4 text-indigo-400" />
                Student Enrollment & Academic Status
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">Update cohort semesters, standing status, and mentor allocations.</p>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Roll Number</th>
                  <th className="py-3 px-4 font-semibold">Student Name</th>
                  <th className="py-3 px-4 font-semibold">Program</th>
                  <th className="py-3 px-4 font-semibold text-center">Semester</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Edit Standing</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {students.map((stu) => (
                  <tr key={stu.id} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-4 font-mono font-bold text-indigo-400">{stu.roll_number}</td>
                    <td className="py-3 px-4 font-medium text-slate-200">{stu.full_name || "Student"}</td>
                    <td className="py-3 px-4 text-slate-300 font-semibold">{stu.program_code || "CS"}</td>
                    <td className="py-3 px-4 text-center font-mono font-bold text-slate-300">Sem {stu.current_semester}</td>
                    <td className="py-3 px-4"><StatusBadge status={stu.academic_status} /></td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => {
                          setEditStudent(stu);
                          setStudentForm({
                            current_semester: stu.current_semester,
                            academic_status: stu.academic_status || "ACTIVE",
                            advisor_lecturer_id: stu.advisor_lecturer_id || "",
                          });
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-slate-700 text-[11px] font-semibold"
                      >
                        <Edit3 className="w-3 h-3" />
                        Modify
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ── 3. FACULTY ALLOCATIONS TAB ───────────────────────────────────── */}
      {activeTab === "allocations" && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <Calendar className="w-4 h-4 text-indigo-400" />
                Course Teaching Allocations
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">Assign faculty members to subject sections for active term.</p>
            </div>

            <button
              onClick={() => setShowAllocModal(true)}
              className="px-3.5 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5 shadow"
            >
              <PlusCircle className="w-3.5 h-3.5" />
              Assign Allocation
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Course Code</th>
                  <th className="py-3 px-4 font-semibold">Course Title</th>
                  <th className="py-3 px-4 font-semibold">Section</th>
                  <th className="py-3 px-4 font-semibold">Assigned Faculty</th>
                  <th className="py-3 px-4 font-semibold text-center">Semester</th>
                  <th className="py-3 px-4 font-semibold text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {allocations.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-4 font-mono font-bold text-indigo-400">{a.course_code}</td>
                    <td className="py-3 px-4 text-slate-100 font-medium">{a.course_title}</td>
                    <td className="py-3 px-4 font-mono font-bold text-slate-300">Sec {a.section || "A"}</td>
                    <td className="py-3 px-4 text-slate-200 font-semibold">{a.lecturer_name || "Faculty Assigned"}</td>
                    <td className="py-3 px-4 text-center font-mono text-slate-400">{a.semester_code}</td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => handleDeleteAllocation(a.id)}
                        className="p-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30 transition"
                        title="Remove Allocation"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ── 4. ATTENDANCE EXCEPTION UNLOCK ────────────────────────────────── */}
      {activeTab === "unlock" && (
        <div className="max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-400 flex items-center justify-center">
              <Lock className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider">
                Attendance Lock Override Exception
              </h2>
              <p className="text-xs text-slate-400">Unlock locked attendance registers with mandatory justification audit trail.</p>
            </div>
          </div>

          <form onSubmit={handleUnlockAttendance} className="space-y-4 pt-2">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Course Allocation *
              </label>
              <select
                required
                value={unlockForm.allocation_id}
                onChange={(e) => setUnlockForm({ ...unlockForm, allocation_id: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              >
                <option value="">Select Course Allocation</option>
                {allocations.map((a) => {
                  const allocId = a.allocation_id || a.id;
                  const room = a.room_number || (typeof a.room === "string" ? a.room : a.room?.room_number) || "";
                  return (
                    <option key={allocId} value={allocId}>
                      {a.course_code} — {a.course_title} (Sec {a.section}{room ? ` • Room ${room}` : ""})
                    </option>
                  );
                })}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Session Date *
                </label>
                <input
                  type="date"
                  required
                  value={unlockForm.session_date}
                  onChange={(e) => setUnlockForm({ ...unlockForm, session_date: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Hour Slot *
                </label>
                <select
                  value={unlockForm.hour_slot}
                  onChange={(e) => setUnlockForm({ ...unlockForm, hour_slot: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                >
                  {[1, 2, 3, 4, 5, 6].map((h) => (
                    <option key={h} value={h}>
                      Hour {h}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Mandatory Administrative Reason *
              </label>
              <textarea
                required
                rows={3}
                placeholder="Detailed reason for override (e.g. Approved medical dispensation or technical outage)..."
                value={unlockForm.reason}
                onChange={(e) => setUnlockForm({ ...unlockForm, reason: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500"
              />
            </div>

            <button
              type="submit"
              disabled={actionLoading}
              className="w-full py-2.5 bg-amber-600 hover:bg-amber-500 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-1.5 shadow"
            >
              <Lock className="w-4 h-4" />
              Authorize Attendance Session Unlock
            </button>
          </form>
        </div>
      )}

      {/* ── 5. PUBLISH NOTICE TAB ────────────────────────────────────────── */}
      {activeTab === "notices" && (
        <div className="max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-600/10 border border-indigo-500/20 text-indigo-400 flex items-center justify-center">
              <Bell className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider">
                Publish Autonomous Circular / Notice
              </h2>
              <p className="text-xs text-slate-400">Broadcast administrative notices to student and faculty portals.</p>
            </div>
          </div>

          <form onSubmit={handlePublishNotice} className="space-y-4 pt-2">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Notice Title *
              </label>
              <input
                type="text"
                required
                placeholder="e.g. Schedule for End-Semester Practical Examinations"
                value={noticeForm.title}
                onChange={(e) => setNoticeForm({ ...noticeForm, title: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Priority Level *
                </label>
                <select
                  value={noticeForm.priority}
                  onChange={(e) => setNoticeForm({ ...noticeForm, priority: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                >
                  <option value="GENERAL">GENERAL</option>
                  <option value="HIGH">HIGH</option>
                  <option value="URGENT">URGENT</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Target Scope
                </label>
                <select
                  value={noticeForm.department_id}
                  onChange={(e) => setNoticeForm({ ...noticeForm, department_id: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                >
                  <option value="">Campus Wide (All Departments)</option>
                  <option value="1">Computer Science</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Notice Content / Body *
              </label>
              <textarea
                required
                rows={4}
                placeholder="Complete announcement text..."
                value={noticeForm.content}
                onChange={(e) => setNoticeForm({ ...noticeForm, content: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500"
              />
            </div>

            <button
              type="submit"
              disabled={actionLoading}
              className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-1.5 shadow"
            >
              <Bell className="w-4 h-4" />
              Publish Circular
            </button>
          </form>
        </div>
      )}

      {/* ── MODAL: ADD TIMETABLE SLOT (WITH 409 CONFLICT HIGHLIGHT) ───────── */}
      {showSlotModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setShowSlotModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1">Schedule Timetable Slot</h3>
            <p className="text-xs text-slate-400 mb-4">Assign room and time slot with automatic clash checks.</p>

            {timetableConflict && (
              <div className="p-3.5 rounded-xl bg-rose-500/10 border-2 border-rose-500/40 text-rose-300 text-xs mb-4 space-y-1 animate-fadeIn">
                <div className="flex items-center gap-2 font-bold uppercase text-rose-400">
                  <AlertTriangle className="w-4 h-4" />
                  <span>409 Conflict: {timetableConflict.conflict_type}</span>
                </div>
                <p>{timetableConflict.message}</p>
                {timetableConflict.conflicting_slot && (
                  <p className="text-[11px] text-rose-200/80 font-mono">
                    Clash in {(typeof timetableConflict.conflicting_slot.room === 'object' ? (timetableConflict.conflicting_slot.room?.name || timetableConflict.conflicting_slot.room?.room_number) : timetableConflict.conflicting_slot.room) || timetableConflict.conflicting_slot.classroom || "Room"} ({timetableConflict.conflicting_slot.start_time} - {timetableConflict.conflicting_slot.end_time})
                  </p>
                )}
              </div>
            )}

            <form onSubmit={handleAddSlot} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Course Allocation *
                </label>
                <select
                  required
                  value={slotForm.allocation_id}
                  onChange={(e) => setSlotForm({ ...slotForm, allocation_id: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                >
                  <option value="">Select Allocation</option>
                  {allocations.map((a) => {
                    const allocId = a.allocation_id || a.id;
                    const room = a.room_number || (typeof a.room === "string" ? a.room : a.room?.room_number) || "";
                    return (
                      <option key={allocId} value={allocId}>
                        {a.course_code} — {a.course_title} (Sec {a.section}{room ? ` • Room ${room}` : ""})
                      </option>
                    );
                  })}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Day of Week *
                  </label>
                  <select
                    value={slotForm.day_of_week}
                    onChange={(e) => setSlotForm({ ...slotForm, day_of_week: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                  >
                    {DAYS.map((d) => (
                      <option key={d.code} value={d.code}>{d.label} ({d.code})</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Slot Type *
                  </label>
                  <select
                    value={slotForm.slot_type}
                    onChange={(e) => setSlotForm({ ...slotForm, slot_type: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                  >
                    <option value="LECTURE">LECTURE</option>
                    <option value="LAB">LAB</option>
                    <option value="TUTORIAL">TUTORIAL</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Room / Hall *
                </label>
                <select
                  required
                  value={slotForm.room || slotForm.classroom || ""}
                  onChange={(e) => setSlotForm({ ...slotForm, room: e.target.value, classroom: e.target.value })}
                  className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
                >
                  <option value="" className="bg-slate-900 text-slate-100">Select Campus Room</option>
                  {rooms.map((r) => (
                    <option key={r.id} value={r.room_code} className="bg-slate-900 text-slate-100">
                      {r.room_code} — {r.name} ({r.building}, Cap: {r.capacity})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Start Time *
                  </label>
                  <input
                    type="time"
                    required
                    value={slotForm.start_time}
                    onChange={(e) => setSlotForm({ ...slotForm, start_time: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    End Time *
                  </label>
                  <input
                    type="time"
                    required
                    value={slotForm.end_time}
                    onChange={(e) => setSlotForm({ ...slotForm, end_time: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={actionLoading}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
              >
                Schedule Slot
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: EDIT STUDENT STANDING ─────────────────────────────────── */}
      {editStudent && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setEditStudent(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1">
              Modify Standing &bull; {editStudent.roll_number}
            </h3>
            <p className="text-xs text-slate-400 mb-4">{editStudent.full_name}</p>

            <form onSubmit={handleSaveStudent} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Current Semester *
                </label>
                <select
                  required
                  value={String(studentForm.current_semester)}
                  onChange={(e) => setStudentForm({ ...studentForm, current_semester: e.target.value })}
                  className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
                >
                  {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((semNum) => (
                    <option key={semNum} value={String(semNum)} className="bg-slate-900 text-slate-100">
                      Semester {semNum}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Academic Standing Status *
                </label>
                <select
                  value={studentForm.academic_status}
                  onChange={(e) => setStudentForm({ ...studentForm, academic_status: e.target.value })}
                  className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
                >
                  <option value="ACTIVE" className="bg-slate-900 text-slate-100">ACTIVE</option>
                  <option value="PROBATION" className="bg-slate-900 text-slate-100">PROBATION</option>
                  <option value="SUSPENDED" className="bg-slate-900 text-slate-100">SUSPENDED</option>
                  <option value="ALUMNI" className="bg-slate-900 text-slate-100">ALUMNI</option>
                </select>
              </div>

              <button
                type="submit"
                disabled={actionLoading}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
              >
                Save Academic Standing
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: CREATE ALLOCATION ─────────────────────────────────────── */}
      {showAllocModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setShowAllocModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-4">Assign Course Allocation</h3>

            <form onSubmit={handleCreateAllocation} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Course *
                </label>
                <select
                  required
                  value={allocForm.course_id}
                  onChange={(e) => setAllocForm({ ...allocForm, course_id: e.target.value })}
                  className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
                >
                  <option value="" className="bg-slate-900 text-slate-100">Select Course</option>
                  {courses.map((c) => (
                    <option key={c.id} value={c.id} className="bg-slate-900 text-slate-100">
                      {c.code} - {c.title}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Semester *
                  </label>
                  <select
                    required
                    value={allocForm.semester_id}
                    onChange={(e) => setAllocForm({ ...allocForm, semester_id: e.target.value })}
                    className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
                  >
                    <option value="" className="bg-slate-900 text-slate-100">Select Semester</option>
                    {semesters.map((s) => (
                      <option key={s.id} value={s.id} className="bg-slate-900 text-slate-100">
                        {s.code}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Section *
                  </label>
                  <select
                    required
                    value={allocForm.section}
                    onChange={(e) => setAllocForm({ ...allocForm, section: e.target.value })}
                    className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
                  >
                    {["A", "B", "C", "D"].map((sec) => (
                      <option key={sec} value={sec} className="bg-slate-900 text-slate-100">
                        Section {sec}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Assigned Lecturer *
                </label>
                <select
                  required
                  value={allocForm.lecturer_id}
                  onChange={(e) => setAllocForm({ ...allocForm, lecturer_id: e.target.value })}
                  className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
                >
                  <option value="" className="bg-slate-900 text-slate-100">Select Lecturer</option>
                  {lecturerOptions.map((l) => (
                    <option key={l.id} value={l.id} className="bg-slate-900 text-slate-100">
                      {l.name} (User #{l.id})
                    </option>
                  ))}
                </select>
              </div>

              <button
                type="submit"
                disabled={actionLoading}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
              >
                Assign Allocation
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
