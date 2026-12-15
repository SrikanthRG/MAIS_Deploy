/**
 * frontend/src/pages/academic_office/AoExamControl.jsx
 * Academic Office Portal - Tab 3: Examination Control & Results Moderation
 * Features: Exam schedule manager with 409 clash alert, mark exception unlock & moderation,
 * batch result publication (SGPA computation), and official sealed transcript streaming.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  FileCheck, Calendar, Lock, Unlock, Award, Download,
  AlertTriangle, CheckCircle2, Search, Trash2, X, RefreshCw
} from "lucide-react";
import { apiRequest, downloadPdf } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function AoExamControl() {
  const [activeTab, setActiveTab] = useState("schedules"); // "schedules" | "unlock" | "moderate" | "publish" | "transcripts"

  const [schedules, setSchedules] = useState([]);
  const [allocations, setAllocations] = useState([]);
  const [semesters, setSemesters] = useState([]);
  const [students, setStudents] = useState([]);
  const [programs, setPrograms] = useState([]);
  const [rooms, setRooms] = useState([]);

  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);

  // Exam Schedule Form & Conflict
  const [showScheduleModal, setShowScheduleModal] = useState(false);
  const [schedForm, setSchedForm] = useState({
    allocation_id: "",
    exam_date: new Date().toISOString().split("T")[0],
    start_time: "10:00",
    end_time: "13:00",
    venue: "",
  });
  const [schedConflict, setSchedConflict] = useState(null);

  // Mark Unlock Form
  const [unlockForm, setUnlockForm] = useState({
    allocation_id: "",
    component_id: "",
    reason: "",
  });

  // Mark Moderation Form
  const [moderateForm, setModerateForm] = useState({
    mark_id: "",
    moderated_score: "",
    reason: "",
  });

  // Result Publication Form
  const [pubSemId, setPubSemId] = useState("");
  const [pubProgramId, setPubProgramId] = useState("");
  const [showPubModal, setShowPubModal] = useState(false);

  // Transcript Search
  const [searchRoll, setSearchRoll] = useState("");
  const [foundStudent, setFoundStudent] = useState(null);
  const [downloadingTranscript, setDownloadingTranscript] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setFeedback(null);
    setIsMaintenance(false);
    try {
      const [schedRes, allocRes, semRes, stuRes, progRes, rmRes] = await Promise.all([
        apiRequest("/api/exams/schedules"),
        apiRequest("/api/academics/allocations"),
        apiRequest("/api/academics/semesters"),
        apiRequest("/api/academics/students"),
        apiRequest("/api/academics/programs").catch(() => ({ programs: [] })),
        apiRequest("/api/academics/public/rooms", { skipAuthRedirect: true }).catch(() => ({ rooms: [] })),
      ]);
      setSchedules(schedRes || []);
      setAllocations(Array.isArray(allocRes) ? allocRes : (allocRes?.allocations || allocRes?.courses || []));
      setSemesters(semRes?.semesters || []);
      setStudents(stuRes?.students || []);
      setPrograms(progRes?.programs || []);
      const roomList = rmRes?.rooms || [];
      setRooms(roomList);
      if (roomList.length > 0) {
        setSchedForm((prev) => (prev.venue ? prev : { ...prev, venue: roomList[0].room_code }));
      }
      if (semRes?.semesters?.length > 0 && !pubSemId) {
        setPubSemId(String(semRes.semesters[0].id));
      }
    } catch (err) {
      if (err.status === 503 || err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setFeedback({ type: "error", message: err.message || "Failed to load examination records." });
      }
    } finally {
      setLoading(false);
    }
  }, [pubSemId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Create Exam Schedule with 409 conflict
  const handleCreateSchedule = async (e) => {
    e.preventDefault();
    setActionLoading(true);
    setSchedConflict(null);
    setFeedback(null);
    try {
      await apiRequest("/api/exams/schedules", {
        method: "POST",
        body: {
          allocation_id: parseInt(schedForm.allocation_id, 10),
          exam_date: schedForm.exam_date,
          start_time: schedForm.start_time,
          end_time: schedForm.end_time,
          venue: schedForm.venue.trim(),
        },
      });
      setFeedback({ type: "success", message: "Exam session scheduled." });
      setShowScheduleModal(false);
      await loadData();
    } catch (err) {
      if (err.status === 409 || err.code === "EXAM_ROOM_CONFLICT") {
        setSchedConflict(err.message || "Conflict: Room or session already booked at this time.");
      } else {
        setFeedback({ type: "error", message: err.message || "Failed to schedule exam." });
      }
    } finally {
      setActionLoading(false);
    }
  };

  // Delete Exam Schedule
  const handleDeleteSchedule = async (id) => {
    if (!window.confirm("Delete this examination slot?")) return;
    try {
      await apiRequest(`/api/exams/schedules/${id}`, { method: "DELETE" });
      setFeedback({ type: "success", message: "Exam schedule slot deleted." });
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to delete schedule." });
    }
  };

  // Mark Unlock Exception
  const handleUnlockMarks = async (e) => {
    e.preventDefault();
    setActionLoading(true);
    setFeedback(null);
    try {
      const res = await apiRequest("/api/exams/marks/unlock", {
        method: "POST",
        body: {
          allocation_id: parseInt(unlockForm.allocation_id, 10),
          component_id: unlockForm.component_id ? parseInt(unlockForm.component_id, 10) : undefined,
          reason: unlockForm.reason.trim(),
        },
      });
      setFeedback({
        type: "success",
        message: `Unlocked ${res.unlocked_marks || 0} marks records for faculty re-entry.`,
      });
      setUnlockForm({ allocation_id: "", component_id: "", reason: "" });
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to unlock marks." });
    } finally {
      setActionLoading(false);
    }
  };

  // Moderate Mark
  const handleModerateMark = async (e) => {
    e.preventDefault();
    setActionLoading(true);
    setFeedback(null);
    try {
      const res = await apiRequest(`/api/exams/marks/${moderateForm.mark_id}/moderate`, {
        method: "PATCH",
        body: {
          moderated_score: parseFloat(moderateForm.moderated_score),
          reason: moderateForm.reason.trim(),
        },
      });
      setFeedback({
        type: "success",
        message: `Mark ID ${moderateForm.mark_id} moderated to ${res.moderated_score} (${res.moderation_type || "ADJUSTED"}).`,
      });
      setModerateForm({ mark_id: "", moderated_score: "", reason: "" });
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to moderate mark." });
    } finally {
      setActionLoading(false);
    }
  };

  // Publish Results
  const handlePublishResults = async () => {
    if (!pubSemId) return;
    setActionLoading(true);
    setShowPubModal(false);
    setFeedback(null);
    try {
      const res = await apiRequest("/api/exams/results/publish", {
        method: "POST",
        body: {
          semester_id: parseInt(pubSemId, 10),
          program_id: pubProgramId ? parseInt(pubProgramId, 10) : undefined,
        },
      });
      setFeedback({
        type: "success",
        message: `Results published! SGPA/CGPA computed for ${res.processed_students || 0} students. Status: ${res.status}.`,
      });
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to publish official results." });
    } finally {
      setActionLoading(false);
    }
  };

  // Transcript Search & Download
  const handleSearchStudent = (e) => {
    e.preventDefault();
    const query = searchRoll.trim().toUpperCase();
    const match = students.find((s) => s.roll_number?.toUpperCase() === query);
    if (match) {
      setFoundStudent(match);
      setFeedback(null);
    } else {
      setFoundStudent(null);
      setFeedback({ type: "error", message: `No student found with Roll Number "${query}".` });
    }
  };

  const handleDownloadOfficialTranscript = async () => {
    if (!foundStudent) return;
    setDownloadingTranscript(true);
    try {
      await downloadPdf(
        `/api/exams/transcripts/${foundStudent.id}/official`,
        `Official_Transcript_${foundStudent.roll_number}.pdf`
      );
    } catch (err) {
      alert(err.message || "Failed to generate official sealed transcript.");
    } finally {
      setDownloadingTranscript(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Examination Control Suite...</p>
      </div>
    );
  }

  if (isMaintenance) {
    return <ModuleUnavailable module="Examinations" onRetry={loadData} />;
  }

  return (
    <div className="space-y-6">
      {/* ── HEADER & TAB SELECTOR ───────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <FileCheck className="w-5 h-5 text-indigo-400" />
            Examination Control & Results Publication
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Administer examination schedules, mark unlock exceptions, result publication, and official transcripts.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 bg-slate-800/80 p-1.5 rounded-xl border border-slate-700/60">
          {[
            { id: "schedules", label: "Exam Schedules", icon: Calendar },
            { id: "unlock", label: "Mark Unlock", icon: Unlock },
            { id: "moderate", label: "Mark Moderation", icon: Award },
            { id: "publish", label: "Publish Results", icon: FileCheck },
            { id: "transcripts", label: "Official Transcripts", icon: Download },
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

      {/* ── 1. EXAM SCHEDULES TAB ────────────────────────────────────────── */}
      {activeTab === "schedules" && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <Calendar className="w-4 h-4 text-indigo-400" />
                Scheduled Examination Timetable
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">Automated venue conflict verification on scheduled papers.</p>
            </div>

            <button
              onClick={() => {
                setShowScheduleModal(true);
                setSchedConflict(null);
              }}
              className="px-3.5 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5 shadow"
            >
              <FileCheck className="w-3.5 h-3.5" />
              Schedule Paper
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-800/60 border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Date</th>
                  <th className="py-3 px-4 font-semibold">Time Slot</th>
                  <th className="py-3 px-4 font-semibold">Course Code</th>
                  <th className="py-3 px-4 font-semibold">Subject Title</th>
                  <th className="py-3 px-4 font-semibold">Venue Hall</th>
                  <th className="py-3 px-4 font-semibold text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {schedules.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-4 text-slate-200 font-medium">
                      {new Date(s.exam_date).toLocaleDateString()}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-400">{s.start_time} - {s.end_time}</td>
                    <td className="py-3 px-4 font-mono font-bold text-indigo-400">{s.course_code}</td>
                    <td className="py-3 px-4 text-slate-100">{s.course_title}</td>
                    <td className="py-3 px-4 text-slate-300 font-semibold">{s.venue}</td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => handleDeleteSchedule(s.id)}
                        className="p-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30 transition"
                        title="Delete Exam Slot"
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

      {/* ── 2. MARK UNLOCK TAB ───────────────────────────────────────────── */}
      {activeTab === "unlock" && (
        <div className="max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-400 flex items-center justify-center">
              <Unlock className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider">
                Mark Exception Unlock Authorization
              </h2>
              <p className="text-xs text-slate-400">Unlock finalized marks back to DRAFT state for faculty correction.</p>
            </div>
          </div>

          <form onSubmit={handleUnlockMarks} className="space-y-4 pt-2">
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

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Component ID (Optional, blank unlocks all components)
              </label>
              <input
                type="number"
                placeholder="Leave blank for entire course"
                value={unlockForm.component_id}
                onChange={(e) => setUnlockForm({ ...unlockForm, component_id: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Formal Justification / Reason *
              </label>
              <textarea
                required
                rows={3}
                placeholder="Specify justification approved by Department Examination Committee..."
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
              <Unlock className="w-4 h-4" />
              Authorize Mark Unlock
            </button>
          </form>
        </div>
      )}

      {/* ── 3. MARK MODERATION TAB ───────────────────────────────────────── */}
      {activeTab === "moderate" && (
        <div className="max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-600/10 border border-indigo-500/20 text-indigo-400 flex items-center justify-center">
              <Award className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider">
                Autonomous Mark Moderation & Grace Points
              </h2>
              <p className="text-xs text-slate-400">Apply board of examiners moderation adjustments to student marks.</p>
            </div>
          </div>

          <form onSubmit={handleModerateMark} className="space-y-4 pt-2">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Student Mark ID *
              </label>
              <input
                type="number"
                required
                placeholder="e.g. 1"
                value={moderateForm.mark_id}
                onChange={(e) => setModerateForm({ ...moderateForm, mark_id: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Adjusted Moderated Score *
              </label>
              <input
                type="number"
                step="0.1"
                required
                placeholder="e.g. 45.0"
                value={moderateForm.moderated_score}
                onChange={(e) => setModerateForm({ ...moderateForm, moderated_score: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Board Moderation Reason *
              </label>
              <textarea
                required
                rows={3}
                placeholder="Board of Examiners resolution reference and rationale..."
                value={moderateForm.reason}
                onChange={(e) => setModerateForm({ ...moderateForm, reason: e.target.value })}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-xs text-white placeholder-slate-500"
              />
            </div>

            <button
              type="submit"
              disabled={actionLoading}
              className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-1.5 shadow"
            >
              <Award className="w-4 h-4" />
              Apply Moderated Score
            </button>
          </form>
        </div>
      )}

      {/* ── 4. PUBLISH RESULTS TAB ───────────────────────────────────────── */}
      {activeTab === "publish" && (
        <div className="max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 flex items-center justify-center">
              <FileCheck className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider">
                Official Result Publication & SGPA Generation
              </h2>
              <p className="text-xs text-slate-400">Compute cumulative GPA and publish results to student portals.</p>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 text-xs text-slate-300 space-y-2">
            <span className="font-bold text-white block uppercase text-[11px]">Prerequisite Verification:</span>
            <ul className="list-disc pl-5 space-y-1 text-slate-400">
              <li>All allocated course components must be locked or moderated.</li>
              <li>Calculates SGPA on 10.0 scale based on approved course credits.</li>
              <li>Updates student cumulative grade point averages (CGPA).</li>
            </ul>
          </div>

          <div className="grid grid-cols-2 gap-3 pt-2">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Semester *
              </label>
              <select
                value={pubSemId}
                onChange={(e) => setPubSemId(e.target.value)}
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              >
                {semesters.map((s) => (
                  <option key={s.id} value={s.id}>{s.code}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                Program (Optional)
              </label>
              <select
                value={pubProgramId}
                onChange={(e) => setPubProgramId(e.target.value)}
                className="w-full bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
              >
                <option value="" className="bg-slate-900 text-slate-100">All Study Programmes</option>
                {programs.map((p) => (
                  <option key={p.id} value={String(p.id)} className="bg-slate-900 text-slate-100">
                    {p.code} — {p.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <button
            onClick={() => setShowPubModal(true)}
            disabled={actionLoading || !pubSemId}
            className="w-full py-3 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow-lg shadow-emerald-600/20"
          >
            <FileCheck className="w-4 h-4" />
            Publish Official Semester Results
          </button>
        </div>
      )}

      {/* ── 5. OFFICIAL TRANSCRIPTS TAB ──────────────────────────────────── */}
      {activeTab === "transcripts" && (
        <div className="max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
          <div>
            <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <Download className="w-4 h-4 text-indigo-400" />
              Official Sealed Transcript Generation
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">Generate authenticated, sealed PDF transcripts with full grade history.</p>
          </div>

          <form onSubmit={handleSearchStudent} className="flex gap-2 pt-2">
            <input
              type="text"
              required
              placeholder="Enter Student Roll Number (e.g. 23INF001)"
              value={searchRoll}
              onChange={(e) => setSearchRoll(e.target.value)}
              className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-xs text-white uppercase font-mono"
            />
            <button
              type="submit"
              className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5"
            >
              <Search className="w-3.5 h-3.5" />
              Find Student
            </button>
          </form>

          {foundStudent && (
            <div className="p-5 rounded-xl bg-slate-800/60 border border-slate-700/60 space-y-4 animate-fadeIn">
              <div className="flex items-center justify-between pb-3 border-b border-slate-700">
                <div>
                  <span className="font-mono text-xs font-bold text-indigo-400">{foundStudent.roll_number}</span>
                  <h3 className="text-sm font-bold text-white">{foundStudent.full_name}</h3>
                </div>
                <StatusBadge status={foundStudent.academic_status} />
              </div>

              <div className="grid grid-cols-2 gap-2 text-xs text-slate-300">
                <span>Program: <strong>{foundStudent.program_code || "Computer Science"}</strong></span>
                <span>Current Semester: <strong>Sem {foundStudent.current_semester}</strong></span>
              </div>

              <button
                onClick={handleDownloadOfficialTranscript}
                disabled={downloadingTranscript}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow"
              >
                <Download className="w-4 h-4" />
                {downloadingTranscript ? "Streaming PDF..." : "Download Official Sealed Transcript (PDF)"}
              </button>
            </div>
          )}
        </div>
      )}

      {/* ── MODAL: SCHEDULE EXAM (WITH 409 ROOM CONFLICT) ────────────────── */}
      {showScheduleModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setShowScheduleModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-1">Schedule Examination Paper</h3>
            <p className="text-xs text-slate-400 mb-4">Assign venue and date with automated room collision prevention.</p>

            {schedConflict && (
              <div className="p-3.5 rounded-xl bg-rose-500/10 border-2 border-rose-500/40 text-rose-300 text-xs mb-4 space-y-1 animate-fadeIn">
                <div className="flex items-center gap-2 font-bold uppercase text-rose-400">
                  <AlertTriangle className="w-4 h-4" />
                  <span>409 Conflict: EXAM_ROOM_CONFLICT</span>
                </div>
                <p>{schedConflict}</p>
              </div>
            )}

            <form onSubmit={handleCreateSchedule} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Course Allocation *
                </label>
                <select
                  required
                  value={schedForm.allocation_id}
                  onChange={(e) => setSchedForm({ ...schedForm, allocation_id: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                >
                  <option value="">Select Course</option>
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

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Examination Date *
                </label>
                <input
                  type="date"
                  required
                  value={schedForm.exam_date}
                  onChange={(e) => setSchedForm({ ...schedForm, exam_date: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    Start Time *
                  </label>
                  <input
                    type="time"
                    required
                    value={schedForm.start_time}
                    onChange={(e) => setSchedForm({ ...schedForm, start_time: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                    End Time *
                  </label>
                  <input
                    type="time"
                    required
                    value={schedForm.end_time}
                    onChange={(e) => setSchedForm({ ...schedForm, end_time: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  Examination Venue *
                </label>
                <select
                  required
                  value={schedForm.venue}
                  onChange={(e) => setSchedForm({ ...schedForm, venue: e.target.value })}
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

              <button
                type="submit"
                disabled={actionLoading}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
              >
                Schedule Paper
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: CONFIRM RESULT PUBLICATION ────────────────────────────── */}
      {showPubModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative text-center">
            <div className="w-12 h-12 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center mx-auto mb-3 border border-emerald-500/30">
              <FileCheck className="w-6 h-6" />
            </div>

            <h3 className="text-base font-bold text-white mb-2">Confirm Official Result Publication</h3>
            <p className="text-xs text-slate-300 leading-relaxed mb-6">
              Publishing results will compute semester grade points (SGPA/CGPA), generate official electronic grade slips, and release results to all student portals.
              This operation writes an immutable record to the audit chain.
            </p>

            <div className="flex gap-3">
              <button
                onClick={() => setShowPubModal(false)}
                className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
              >
                Cancel
              </button>
              <button
                onClick={handlePublishResults}
                className="flex-1 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-bold transition shadow-lg shadow-emerald-600/30"
              >
                Publish Now
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
