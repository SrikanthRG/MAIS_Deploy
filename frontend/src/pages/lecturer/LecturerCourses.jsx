/**
 * frontend/src/pages/lecturer/LecturerCourses.jsx
 * Lecturer Portal - Tab 1: My Courses
 * Features: Allocated teaching subjects, weekly class schedule,
 * student enrollment roster modal, and official syllabus PDF upload.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  BookOpen, Users, Calendar, Upload, Download, FileText,
  Clock, MapPin, CheckCircle2, AlertCircle, X, RefreshCw
} from "lucide-react";
import { apiRequest, downloadPdf } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function LecturerCourses() {
  const [courses, setCourses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isMaintenance, setIsMaintenance] = useState(false);

  // Roster Modal
  const [selectedRosterAlloc, setSelectedRosterAlloc] = useState(null);
  const [rosterData, setRosterData] = useState([]);
  const [rosterLoading, setRosterLoading] = useState(false);
  const [rosterError, setRosterError] = useState(null);

  // Syllabus Upload Modal
  const [uploadAlloc, setUploadAlloc] = useState(null);
  const [syllabusFile, setSyllabusFile] = useState(null);
  const [uploadLoading, setUploadLoading] = useState(false);
  const [uploadFeedback, setUploadFeedback] = useState(null);

  const loadCourses = useCallback(async () => {
    setLoading(true);
    setError(null);
    setIsMaintenance(false);
    try {
      const res = await apiRequest("/api/academics/lecturer/courses");
      setCourses(res?.courses || []);
    } catch (err) {
      if (err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setError(err.message || "Failed to load assigned courses.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCourses();
  }, [loadCourses]);

  const openRosterModal = async (course) => {
    setSelectedRosterAlloc(course);
    setRosterLoading(true);
    setRosterError(null);
    try {
      const res = await apiRequest(`/api/academics/lecturer/courses/${course.allocation_id}/roster`);
      setRosterData(res?.roster || []);
    } catch (err) {
      setRosterError(err.message || "Failed to load course roster.");
    } finally {
      setRosterLoading(false);
    }
  };

  const handleUploadSyllabus = async (e) => {
    e.preventDefault();
    if (!uploadAlloc || !syllabusFile) return;

    setUploadLoading(true);
    setUploadFeedback(null);
    const formData = new FormData();
    formData.append("file", syllabusFile);

    try {
      await apiRequest(`/api/academics/lecturer/courses/${uploadAlloc.allocation_id}/syllabus`, {
        method: "POST",
        body: formData,
      });
      setUploadFeedback({
        type: "success",
        message: `Official syllabus PDF for ${uploadAlloc.course_code} uploaded successfully!`,
      });
      setSyllabusFile(null);
      await loadCourses();
      setTimeout(() => {
        setUploadAlloc(null);
        setUploadFeedback(null);
      }, 1500);
    } catch (err) {
      setUploadFeedback({
        type: "error",
        message: err.message || "Failed to upload syllabus file. Must be a valid PDF.",
      });
    } finally {
      setUploadLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-4" />
        <p className="text-sm">Loading Allocated Courses...</p>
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

  return (
    <div className="space-y-6">
      {/* ── HEADER ──────────────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <BookOpen className="w-5 h-5 text-indigo-400" />
            Allocated Teaching Subjects & Rosters
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Manage your assigned courses, view enrolled students, and publish official curriculum syllabi.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="bg-slate-800/80 border border-slate-700/60 px-4 py-2 rounded-xl text-right">
            <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">Assigned Sections</span>
            <span className="text-lg font-black text-indigo-400">{courses.length}</span>
          </div>
        </div>
      </div>

      {/* ── COURSE ALLOCATIONS GRID ──────────────────────────────────────── */}
      {courses.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-12 text-center text-slate-500 italic">
          No courses currently allocated to your faculty profile for this active semester.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {courses.map((course, idx) => (
            <div
              key={idx}
              className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col justify-between hover:border-slate-700 transition"
            >
              <div>
                <div className="flex items-start justify-between gap-3 mb-3">
                  <div>
                    <span className="font-mono text-xs font-bold text-indigo-400 uppercase">
                      {course.course_code} &bull; Section {course.section || "A"}
                    </span>
                    <h3 className="text-base font-bold text-white mt-0.5">{course.course_title}</h3>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-indigo-500/10 text-indigo-300 border border-indigo-500/20 shrink-0">
                    {course.credits} Credits
                  </span>
                </div>

                <div className="grid grid-cols-3 gap-3 p-3 rounded-xl bg-slate-800/40 border border-slate-800 text-xs my-3">
                  <div>
                    <span className="text-slate-400 block text-[10px] uppercase">Enrolled Students</span>
                    <span className="font-semibold text-slate-200">
                      {course.enrolled_count} / {course.capacity}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[10px] uppercase">Assigned Room</span>
                    <span className="font-semibold text-indigo-300 flex items-center gap-1">
                      <MapPin className="w-3 h-3 text-indigo-400" />
                      {course.room_number || (course.room && course.room.room_number) || "TBA"} ({course.building || (course.room && course.room.building) || "Campus"})
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[10px] uppercase">Syllabus Status</span>
                    <span className={course.syllabus_url ? "text-emerald-400 font-semibold flex items-center gap-1" : "text-amber-400 font-semibold"}>
                      {course.syllabus_url ? "Uploaded" : "Pending Upload"}
                    </span>
                  </div>
                </div>

                {/* Timetable Slots */}
                {course.timetable_slots && course.timetable_slots.length > 0 && (
                  <div className="my-3">
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 block mb-1.5">
                      Weekly Schedule:
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {course.timetable_slots.map((slot, sIdx) => (
                        <span
                          key={sIdx}
                          className="px-2.5 py-1 rounded-lg bg-slate-800 border border-slate-700 text-[11px] text-slate-300 flex items-center gap-1"
                        >
                          <Clock className="w-3 h-3 text-slate-500" />
                          <strong className="text-indigo-400">{slot.day_of_week?.slice(0, 3)}</strong> {slot.start_time}–{slot.end_time} ({slot.room?.room_number || slot.classroom || "Room"})
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Action Buttons */}
              <div className="pt-4 mt-2 border-t border-slate-800 flex items-center justify-between gap-3">
                <button
                  onClick={() => openRosterModal(course)}
                  className="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 hover:text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5 border border-slate-700"
                >
                  <Users className="w-3.5 h-3.5 text-indigo-400" />
                  View Student Roster ({course.enrolled_count})
                </button>

                <div className="flex items-center gap-2">
                  <button
                    onClick={() => downloadPdf(`/api/academics/syllabi/${course.course_id || course.id}`, `${course.course_code || course.code}_syllabus.pdf`)}
                    className="p-2 bg-slate-800 hover:bg-slate-700 text-indigo-300 hover:text-white rounded-xl border border-slate-700 transition"
                    title="Download Official Syllabus PDF"
                  >
                    <Download className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => {
                      setUploadAlloc(course);
                      setSyllabusFile(null);
                      setUploadFeedback(null);
                    }}
                    className="px-3.5 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition flex items-center gap-1.5 shadow-md shadow-indigo-600/20"
                  >
                    <Upload className="w-3.5 h-3.5" />
                    Upload Syllabus
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── MODAL 1: VIEW STUDENT ROSTER ─────────────────────────────────── */}
      {selectedRosterAlloc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-2xl w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative max-h-[85vh] flex flex-col">
            <button
              onClick={() => setSelectedRosterAlloc(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-3 mb-4 pb-4 border-b border-slate-800">
              <div className="w-10 h-10 rounded-xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center">
                <Users className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">
                  Class Enrollment Roster &bull; {selectedRosterAlloc.course_code}
                </h3>
                <p className="text-xs text-slate-400">{selectedRosterAlloc.course_title} (Section {selectedRosterAlloc.section || "A"})</p>
              </div>
            </div>

            {rosterLoading ? (
              <div className="py-16 text-center text-slate-400 flex flex-col items-center">
                <RefreshCw className="w-6 h-6 animate-spin text-indigo-500 mb-2" />
                <span className="text-xs">Fetching registered student roster...</span>
              </div>
            ) : rosterError ? (
              <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs">
                {rosterError}
              </div>
            ) : rosterData.length === 0 ? (
              <p className="py-12 text-center text-slate-500 text-xs italic">No students currently enrolled in this section.</p>
            ) : (
              <div className="overflow-y-auto flex-1 pr-1">
                <table className="w-full text-left text-xs border-collapse">
                  <thead className="sticky top-0 bg-slate-900">
                    <tr className="border-b border-slate-800 text-slate-400 uppercase tracking-wider text-[10px]">
                      <th className="py-2.5 px-3 font-semibold">Roll No</th>
                      <th className="py-2.5 px-3 font-semibold">Student Name</th>
                      <th className="py-2.5 px-3 font-semibold">Institutional Email</th>
                      <th className="py-2.5 px-3 font-semibold text-right">Attendance %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {rosterData.map((stu, sIdx) => (
                      <tr key={sIdx} className="hover:bg-slate-800/30 transition">
                        <td className="py-2.5 px-3 font-mono font-bold text-indigo-400">
                          {stu.roll_number}
                        </td>
                        <td className="py-2.5 px-3 font-medium text-slate-200">
                          {stu.full_name}
                        </td>
                        <td className="py-2.5 px-3 text-slate-400 font-mono text-[11px]">
                          {stu.email || "—"}
                        </td>
                        <td className="py-2.5 px-3 text-right">
                          <StatusBadge status={stu.attendance_pct} type="attendance" />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── MODAL 2: UPLOAD SYLLABUS PDF ─────────────────────────────────── */}
      {uploadAlloc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setUploadAlloc(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center">
                <Upload className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">Upload Syllabus Document</h3>
                <p className="text-xs text-slate-400">{uploadAlloc.course_code} &bull; {uploadAlloc.course_title}</p>
              </div>
            </div>

            {uploadFeedback && (
              <div className={`p-3 rounded-xl border text-xs mb-4 flex items-center gap-2 ${
                uploadFeedback.type === "success"
                  ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-300"
                  : "bg-rose-500/10 border-rose-500/20 text-rose-300"
              }`}>
                {uploadFeedback.type === "success" ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertCircle className="w-4 h-4 shrink-0" />}
                <span>{uploadFeedback.message}</span>
              </div>
            )}

            <form onSubmit={handleUploadSyllabus} className="space-y-4">
              <div className="border-2 border-dashed border-slate-700 hover:border-indigo-500/50 rounded-xl p-6 text-center transition">
                <FileText className="w-8 h-8 text-slate-500 mx-auto mb-2" />
                <label className="cursor-pointer">
                  <span className="text-xs font-semibold text-indigo-400 hover:text-indigo-300 block">
                    {syllabusFile ? syllabusFile.name : "Select Syllabus PDF File"}
                  </span>
                  <span className="text-[11px] text-slate-500 block mt-1">Accepts PDF up to 10MB</span>
                  <input
                    type="file"
                    accept=".pdf,application/pdf"
                    required
                    onChange={(e) => setSyllabusFile(e.target.files[0] || null)}
                    className="hidden"
                  />
                </label>
              </div>

              <button
                type="submit"
                disabled={uploadLoading || !syllabusFile}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs font-semibold transition flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/25"
              >
                {uploadLoading ? "Uploading Document..." : "Save & Publish Syllabus"}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
