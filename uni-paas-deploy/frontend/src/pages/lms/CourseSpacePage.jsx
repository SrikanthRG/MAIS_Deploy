/**
 * frontend/src/pages/lms/CourseSpacePage.jsx
 * Moodle-Inspired LMS Course Space for TUKE MAIS.
 * Features Weeks 1-12 curriculum accordion, material downloads, activity completion tracking,
 * assignment submissions, announcements, and upcoming deadlines.
 */
import React, { useState, useEffect } from "react";
import { useParams, Link } from "react-router-dom";
import {
  BookOpen, ChevronDown, ChevronRight, FileText, Video,
  Code, Download, CheckCircle, Circle, AlertCircle, Calendar,
  Bell, Upload, CheckCircle2, ShieldCheck, User, Building2,
  Clock, Award
} from "lucide-react";
import { apiRequest } from "../../api/client";
import { useAuth } from "../../context/AuthContext";

export default function CourseSpacePage() {
  const { allocationId } = useParams();
  const { user, role } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [expandedWeeks, setExpandedWeeks] = useState({ 1: true });

  // Submission Modal State
  const [submittingAsgn, setSubmittingAsgn] = useState(null);
  const [subFilePath, setSubFilePath] = useState("");
  const [subLoading, setSubLoading] = useState(false);

  // New Material Modal State (for Lecturer)
  const [matModalOpen, setMatModalOpen] = useState(false);
  const [matWeek, setMatWeek] = useState(1);
  const [matTitle, setMatTitle] = useState("");
  const [matTopic, setMatTopic] = useState("");
  const [matType, setMatType] = useState("SLIDES");
  const [matUrl, setMatUrl] = useState("");

  const fetchLms = async () => {
    setLoading(true);
    try {
      const res = await apiRequest(`/api/academics/courses/${allocationId}/lms`);
      setData(res);
    } catch (err) {
      setError(err.message || "Failed to load LMS workspace.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLms();
  }, [allocationId]);

  const toggleWeek = (w) => {
    setExpandedWeeks((prev) => ({ ...prev, [w]: !prev[w] }));
  };

  const handleToggleCompletion = async (matId, currentStatus) => {
    if (role !== "STUDENT") return;
    try {
      await apiRequest(`/api/academics/courses/${allocationId}/completions`, {
        method: "POST",
        body: JSON.stringify({ material_id: matId, completed: !currentStatus }),
      });
      fetchLms();
    } catch {
      // Quiet fail
    }
  };

  const handleSubmitAssignment = async (e) => {
    e.preventDefault();
    if (!submittingAsgn) return;
    setSubLoading(true);
    try {
      await apiRequest(`/api/academics/courses/${allocationId}/assignments/${submittingAsgn.id}/submit`, {
        method: "POST",
        body: JSON.stringify({ file_path: subFilePath || "/uploads/solution_submission.zip" }),
      });
      setSubmittingAsgn(null);
      setSubFilePath("");
      fetchLms();
    } catch (err) {
      alert(err.message || "Failed to submit assignment.");
    } finally {
      setSubLoading(false);
    }
  };

  const handleUploadMaterial = async (e) => {
    e.preventDefault();
    try {
      await apiRequest(`/api/academics/courses/${allocationId}/materials`, {
        method: "POST",
        body: JSON.stringify({
          week_number: matWeek,
          title: matTitle,
          topic: matTopic,
          material_type: matType,
          file_url: matUrl || `/static/materials/${data?.allocation?.course_code}_w${matWeek}.pdf`,
        }),
      });
      setMatModalOpen(false);
      setMatTitle("");
      setMatTopic("");
      fetchLms();
    } catch (err) {
      alert(err.message || "Failed to upload material.");
    }
  };

  if (loading) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-16 text-center text-slate-400">
        <div className="w-10 h-10 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-4" />
        <p className="text-sm font-semibold text-slate-300">Loading Moodle LMS Course Space...</p>
        <p className="text-xs text-slate-500 mt-1">Fetching Weeks 1-12 curriculum and learning activities</p>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="bg-rose-500/10 border border-rose-500/30 text-rose-300 p-6 rounded-2xl text-xs flex items-center gap-3">
        <AlertCircle className="w-5 h-5 shrink-0" />
        <div>
          <div className="font-bold text-sm">Unable to Load Course Space</div>
          <div>{error || "Course allocation not found."}</div>
        </div>
      </div>
    );
  }

  const { allocation, progress, weeks, announcements, upcoming_exams } = data;

  return (
    <div className="space-y-6">
      {/* Course Banner Header */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-5">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs font-bold px-2.5 py-0.5 rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                {allocation.course_code}
              </span>
              <span className="text-[11px] font-bold px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                Section {allocation.section}
              </span>
              <span className="text-[11px] font-bold px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                {allocation.credits} ECTS Credits
              </span>
            </div>
            <h1 className="text-2xl font-bold text-white mt-2">{allocation.course_title}</h1>
            <p className="text-xs text-slate-400 mt-1">
              Academic Term: {allocation.term || "WT"} • Year: {allocation.academic_year || "2026/2027"} • Moodle-Integrated Digital Workspace
            </p>
          </div>

          {/* Lecturer Info & Action */}
          <div className="flex items-center gap-3 bg-slate-800/80 p-3 rounded-xl border border-slate-700/80 shrink-0">
            <div className="w-9 h-9 rounded-full bg-indigo-600/30 border border-indigo-500/40 flex items-center justify-center text-indigo-300 font-bold text-xs">
              {allocation.lecturer_name ? allocation.lecturer_name[0] : "T"}
            </div>
            <div className="text-xs">
              <div className="font-bold text-white">{allocation.lecturer_name || "Assigned Faculty"}</div>
              <div className="text-slate-400 text-[11px]">{allocation.lecturer_email}</div>
              <div className="text-slate-500 text-[10px]">{allocation.lecturer_office}</div>
            </div>
          </div>
        </div>

        {/* Progress Bar (Student completion tracking) */}
        <div className="space-y-1.5">
          <div className="flex justify-between text-xs">
            <span className="font-semibold text-slate-300">Course Activity Completion</span>
            <span className="font-bold text-indigo-400">
              {progress.completed_activities} / {progress.total_activities} Completed ({progress.percentage}%)
            </span>
          </div>
          <div className="w-full h-2.5 bg-slate-800 rounded-full overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-indigo-500 to-emerald-400 rounded-full transition-all duration-500"
              style={{ width: `${progress.percentage}%` }}
            />
          </div>
        </div>
      </div>

      {/* Main Two-Column Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Weeks 1-12 Accordion (2 cols) */}
        <div className="lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between pb-2">
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-indigo-400" />
              <span>Weekly Curriculum & Learning Materials</span>
            </h2>
            {(role === "LECTURER" || role === "ACADEMIC_OFFICE") && (
              <button
                onClick={() => setMatModalOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg transition shadow-sm"
              >
                <Upload className="w-3.5 h-3.5" />
                <span>Upload Material</span>
              </button>
            )}
          </div>

          {weeks.map((week) => {
            const isExpanded = expandedWeeks[week.week_number];
            return (
              <div
                key={week.week_number}
                className="bg-slate-900 border border-slate-800 rounded-2xl shadow-lg overflow-hidden transition"
              >
                {/* Accordion Header */}
                <button
                  type="button"
                  onClick={() => toggleWeek(week.week_number)}
                  className="w-full p-4 flex items-center justify-between bg-slate-850 hover:bg-slate-800/80 transition text-left"
                >
                  <div className="flex items-center gap-3">
                    <span className="w-7 h-7 rounded-lg bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 flex items-center justify-center font-bold text-xs">
                      {week.week_number}
                    </span>
                    <div>
                      <div className="text-xs font-bold text-white">{week.title}</div>
                      <div className="text-[11px] text-slate-400">
                        {week.materials.length} Materials • {week.assignments.length} Coursework
                      </div>
                    </div>
                  </div>
                  {isExpanded ? (
                    <ChevronDown className="w-4 h-4 text-slate-400" />
                  ) : (
                    <ChevronRight className="w-4 h-4 text-slate-400" />
                  )}
                </button>

                {/* Accordion Body */}
                {isExpanded && (
                  <div className="p-4 pt-2 space-y-3 border-t border-slate-800/80">
                    {/* Materials List */}
                    {week.materials.length === 0 && week.assignments.length === 0 ? (
                      <p className="text-xs text-slate-500 py-3 italic text-center">
                        No materials released for Week {week.week_number} yet.
                      </p>
                    ) : (
                      <>
                        {week.materials.map((mat) => (
                          <div
                            key={mat.id}
                            className="p-3 bg-slate-800/40 border border-slate-800 hover:border-slate-700 rounded-xl flex items-center justify-between text-xs transition"
                          >
                            <div className="flex items-center gap-3">
                              {role === "STUDENT" && (
                                <button
                                  onClick={() => handleToggleCompletion(mat.id, mat.completed)}
                                  className="text-slate-400 hover:text-emerald-400 transition"
                                  title={mat.completed ? "Mark Incomplete" : "Mark Complete"}
                                >
                                  {mat.completed ? (
                                    <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                                  ) : (
                                    <Circle className="w-5 h-5 text-slate-500 hover:text-slate-300" />
                                  )}
                                </button>
                              )}
                              <div>
                                <div className="font-semibold text-slate-200">{mat.title}</div>
                                <div className="text-[10px] text-slate-400 flex items-center gap-2 mt-0.5">
                                  <span className="uppercase font-bold text-indigo-400">{mat.material_type}</span>
                                  <span>•</span>
                                  <span>{mat.topic}</span>
                                </div>
                              </div>
                            </div>

                            <a
                              href={mat.file_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 rounded-lg transition"
                            >
                              <Download className="w-3 h-3 text-slate-400" />
                              <span>Download</span>
                            </a>
                          </div>
                        ))}

                        {/* Assignments */}
                        {week.assignments.map((asgn) => (
                          <div
                            key={asgn.id}
                            className="p-3.5 bg-indigo-950/20 border border-indigo-800/30 rounded-xl text-xs space-y-2"
                          >
                            <div className="flex items-start justify-between">
                              <div>
                                <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300">
                                  Course Assignment
                                </span>
                                <h4 className="font-bold text-white text-xs mt-1">{asgn.title}</h4>
                              </div>
                              <span className="text-xs font-bold text-indigo-400">
                                Max {asgn.max_score} pts ({asgn.weight_percent}%)
                              </span>
                            </div>

                            {asgn.description && (
                              <p className="text-[11px] text-slate-300">{asgn.description}</p>
                            )}

                            <div className="pt-2 border-t border-indigo-900/40 flex items-center justify-between">
                              <span className="text-[11px] text-slate-400">
                                Deadline: {asgn.hard_deadline?.slice(0, 10)}
                              </span>

                              {asgn.my_submission ? (
                                <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-400">
                                  <CheckCircle className="w-3.5 h-3.5" />
                                  <span>Submitted {asgn.my_submission.grade !== null ? `(Grade: ${asgn.my_submission.grade} pts)` : "(Pending Evaluation)"}</span>
                                </span>
                              ) : role === "STUDENT" ? (
                                <button
                                  onClick={() => setSubmittingAsgn(asgn)}
                                  className="px-3 py-1 text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg transition shadow-sm"
                                >
                                  Submit Assignment
                                </button>
                              ) : null}
                            </div>
                          </div>
                        ))}
                      </>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Right Column: Widgets / Blocks (1 col) */}
        <div className="space-y-6">
          {/* Announcements Block */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-4">
            <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
              <Bell className="w-4 h-4 text-indigo-400" />
              <h3 className="text-xs font-bold text-white uppercase tracking-wider">Latest Announcements</h3>
            </div>
            <div className="space-y-3">
              {announcements.length === 0 ? (
                <p className="text-xs text-slate-500 italic py-2">No active course notices.</p>
              ) : (
                announcements.map((n) => (
                  <div key={n.id} className="p-3 bg-slate-800/50 border border-slate-800 rounded-xl text-xs space-y-1">
                    <div className="font-bold text-slate-200">{n.title}</div>
                    <div className="text-[11px] text-slate-400 line-clamp-2">{n.content}</div>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Upcoming Deadlines Block */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-4">
            <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
              <Calendar className="w-4 h-4 text-emerald-400" />
              <h3 className="text-xs font-bold text-white uppercase tracking-wider">Upcoming Deadlines</h3>
            </div>
            <div className="space-y-2">
              {upcoming_exams.length === 0 ? (
                <p className="text-xs text-slate-500 italic py-2">No scheduled exams for this course.</p>
              ) : (
                upcoming_exams.map((ex) => (
                  <div key={ex.id} className="p-3 bg-slate-800/50 border border-slate-800 rounded-xl text-xs flex justify-between items-center">
                    <div>
                      <div className="font-bold text-white">{ex.exam_type}</div>
                      <div className="text-[11px] text-slate-400">{ex.exam_date} ({ex.start_time}-{ex.end_time})</div>
                    </div>
                    <span className="font-semibold text-indigo-400">{typeof ex.room === 'object' ? (ex.room?.name || ex.room?.room_number || ex.room?.room_code) : (ex.room || ex.classroom)}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Student Assignment Submission Modal */}
      {submittingAsgn && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm">
          <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl">
            <h3 className="text-sm font-bold text-white mb-2">Submit Assignment: {submittingAsgn.title}</h3>
            <p className="text-xs text-slate-400 mb-4">Upload your completed code or report file (.pdf / .zip)</p>

            <form onSubmit={handleSubmitAssignment} className="space-y-4 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Submission File Path</label>
                <input
                  type="text"
                  placeholder="/uploads/student_project_submission.zip"
                  value={subFilePath}
                  onChange={(e) => setSubFilePath(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setSubmittingAsgn(null)}
                  className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={subLoading}
                  className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold shadow-lg shadow-indigo-600/30"
                >
                  {subLoading ? "Submitting..." : "Upload & Submit"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Lecturer Upload Material Modal */}
      {matModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm">
          <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl">
            <h3 className="text-sm font-bold text-white mb-3">Upload Learning Material</h3>
            <form onSubmit={handleUploadMaterial} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Week Number (1-12)</label>
                <input
                  type="number"
                  min="1"
                  max="12"
                  value={matWeek}
                  onChange={(e) => setMatWeek(Number(e.target.value))}
                  className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Title</label>
                <input
                  type="text"
                  placeholder="e.g. Lecture 3: Database Indexing"
                  value={matTitle}
                  onChange={(e) => setMatTitle(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
                  required
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Topic</label>
                <input
                  type="text"
                  placeholder="e.g. Relational Engines"
                  value={matTopic}
                  onChange={(e) => setMatTopic(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
                  required
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Material Type</label>
                <select
                  value={matType}
                  onChange={(e) => setMatType(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
                >
                  <option value="SLIDES">Slides Presentation</option>
                  <option value="RECORDING">Lecture Recording</option>
                  <option value="CODE">Source Code Repository</option>
                  <option value="NOTES">Course Notes</option>
                  <option value="PDF">Standard PDF</option>
                </select>
              </div>

              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setMatModalOpen(false)}
                  className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold shadow-lg shadow-indigo-600/30"
                >
                  Publish Material
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
