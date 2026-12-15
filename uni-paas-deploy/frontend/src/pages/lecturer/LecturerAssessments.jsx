/**
 * frontend/src/pages/lecturer/LecturerAssessments.jsx
 * Lecturer Portal - Tab 3: Assessments & Marks
 * Features: Component weights breakdown with 100% validation rule,
 * draft marks entry grid, and Final Lock workflow with confirmation warning.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  ClipboardList, PlusCircle, Lock, Save, AlertCircle, CheckCircle2,
  Percent, Award, Info, X, RefreshCw
} from "lucide-react";
import { apiRequest } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import ModuleUnavailable from "../../components/ModuleUnavailable";

export default function LecturerAssessments() {
  const [courses, setCourses] = useState([]);
  const [selectedAllocId, setSelectedAllocId] = useState("");

  // Components & Marks
  const [components, setComponents] = useState([]);
  const [roster, setRoster] = useState([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState(null);

  // Editable scores: { [student_id]: { [component_id]: score } }
  const [editScores, setEditScores] = useState({});

  // Active Component for Draft Saving
  const [activeCompId, setActiveCompId] = useState("");

  // Add Component Modal
  const [showCompModal, setShowCompModal] = useState(false);
  const [newComp, setNewComp] = useState({
    title: "",
    component_type: "INTERNAL",
    max_score: 50,
    weight_percent: 25,
  });

  // Lock Confirmation Modal
  const [showLockModal, setShowLockModal] = useState(false);

  // Load Courses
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

  // Load Marks Roster & Components
  const loadAllocationData = useCallback(async () => {
    if (!selectedAllocId) return;
    setLoading(true);
    setFeedback(null);
    try {
      const data = await apiRequest(`/api/exams/lecturer/allocations/${selectedAllocId}/marks`);
      const comps = data?.components || [];
      const students = data?.roster || [];

      setComponents(comps);
      setRoster(students);
      if (comps.length > 0 && !activeCompId) {
        setActiveCompId(String(comps[0].id));
      }

      // Initialize edit scores
      const initialScores = {};
      students.forEach((stu) => {
        initialScores[stu.student_id] = {};
        stu.components.forEach((c) => {
          initialScores[stu.student_id][c.component_id] =
            c.raw_score !== null && c.raw_score !== undefined ? String(c.raw_score) : "";
        });
      });
      setEditScores(initialScores);
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to load marks roster." });
    } finally {
      setLoading(false);
    }
  }, [selectedAllocId, activeCompId]);

  useEffect(() => {
    loadAllocationData();
  }, [loadAllocationData]);

  // Total Component Weight Calculation
  const totalWeight = components.reduce((sum, c) => sum + (c.weight_percent || 0), 0);
  const isWeightValid = Math.abs(totalWeight - 100.0) < 0.01;

  // Check if any component or mark is locked
  const isAnyLocked = roster.some((stu) =>
    stu.components.some((c) => ["LOCKED", "MODERATED", "PUBLISHED"].includes(c.state))
  );

  const handleScoreChange = (studentId, componentId, val) => {
    setEditScores((prev) => ({
      ...prev,
      [studentId]: {
        ...(prev[studentId] || {}),
        [componentId]: val,
      },
    }));
  };

  const handleSaveDraft = async () => {
    if (!selectedAllocId || !activeCompId) return;
    setSaving(true);
    setFeedback(null);

    const compId = parseInt(activeCompId, 10);
    const entries = roster
      .map((stu) => {
        const val = editScores[stu.student_id]?.[compId];
        if (val !== undefined && val !== "" && !isNaN(parseFloat(val))) {
          return { student_id: stu.student_id, raw_score: parseFloat(val) };
        }
        return null;
      })
      .filter(Boolean);

    if (entries.length === 0) {
      setFeedback({ type: "error", message: "Please enter scores for at least one student before saving draft." });
      setSaving(false);
      return;
    }

    try {
      await apiRequest(`/api/exams/lecturer/allocations/${selectedAllocId}/marks/draft`, {
        method: "POST",
        body: {
          component_id: compId,
          entries,
        },
      });
      setFeedback({ type: "success", message: "Draft marks saved successfully!" });
      await loadAllocationData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to save draft marks." });
    } finally {
      setSaving(false);
    }
  };

  const handleFinalLock = async () => {
    if (!selectedAllocId) return;
    setSaving(true);
    setShowLockModal(false);
    setFeedback(null);

    try {
      await apiRequest(`/api/exams/lecturer/allocations/${selectedAllocId}/marks/lock`, {
        method: "POST",
      });
      setFeedback({
        type: "success",
        message: "Marks officially locked! Forwarded to Office of the Controller of Examinations.",
      });
      await loadAllocationData();
    } catch (err) {
      setFeedback({ type: "error", message: err.message || "Failed to lock marks." });
    } finally {
      setSaving(false);
    }
  };

  const handleCreateComponent = async (e) => {
    e.preventDefault();
    if (!selectedAllocId) return;

    try {
      await apiRequest(`/api/exams/lecturer/allocations/${selectedAllocId}/components`, {
        method: "POST",
        body: {
          title: newComp.title.trim(),
          component_type: newComp.component_type,
          max_score: parseFloat(newComp.max_score),
          weight_percent: parseFloat(newComp.weight_percent),
        },
      });
      setShowCompModal(false);
      setNewComp({ title: "", component_type: "INTERNAL", max_score: 50, weight_percent: 25 });
      await loadAllocationData();
    } catch (err) {
      alert(err.message || "Failed to add assessment component.");
    }
  };

  const selectedCourse = courses.find((c) => String(c.allocation_id || c.id) === String(selectedAllocId));

  return (
    <div className="space-y-6">
      {/* ── HEADER & ALLOCATION SELECTOR ─────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <ClipboardList className="w-5 h-5 text-indigo-400" />
            Continuous Internal Assessment & Marks Entry
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Configure assessment weight splits, draft student scores, and lock final semester marks.
          </p>
        </div>

        <div className="w-full sm:w-72">
          <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">
            Selected Subject *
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
      </div>

      {/* ── 1. COMPONENT WEIGHT SPLIT & 100% VALIDATION BAR ──────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-bold text-white uppercase tracking-wider">
                Assessment Scheme Weight Breakdown
              </h2>
              <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                isWeightValid
                  ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                  : "bg-rose-500/10 text-rose-400 border border-rose-500/30"
              }`}>
                {isWeightValid ? "Valid (100% Total)" : `Invalid (${totalWeight}% / 100%)`}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Autonomous regulation requires component weights to sum to exactly 100.0% before final lock.
            </p>
          </div>

          {!isAnyLocked && (
            <button
              onClick={() => setShowCompModal(true)}
              className="px-3.5 py-1.5 bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-slate-700 rounded-xl text-xs font-semibold transition flex items-center gap-1.5 self-start sm:self-auto"
            >
              <PlusCircle className="w-3.5 h-3.5" />
              Add Component
            </button>
          )}
        </div>

        {/* Progress Bar */}
        <div className="w-full bg-slate-800 rounded-full h-2.5 overflow-hidden">
          <div
            className={`h-full transition-all duration-500 ${
              isWeightValid ? "bg-emerald-500" : totalWeight > 100 ? "bg-rose-500" : "bg-amber-500"
            }`}
            style={{ width: `${Math.min(100, totalWeight)}%` }}
          />
        </div>

        {/* Components Badges */}
        <div className="flex flex-wrap gap-2 pt-1">
          {components.map((c) => (
            <div
              key={c.id}
              className="p-2.5 rounded-xl bg-slate-800/60 border border-slate-700/60 flex items-center gap-3 text-xs"
            >
              <div>
                <span className="font-semibold text-white block">{c.title}</span>
                <span className="text-[10px] text-slate-400 uppercase font-mono">
                  {c.component_type} &bull; Max {c.max_score}
                </span>
              </div>
              <span className="px-2 py-0.5 rounded-md font-mono font-bold bg-indigo-500/20 text-indigo-300 text-xs">
                {c.weight_percent}%
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* ── LOCKED BANNER ────────────────────────────────────────────────── */}
      {isAnyLocked && (
        <div className="bg-indigo-500/10 border border-indigo-500/30 rounded-2xl p-4 flex items-center gap-3 text-xs text-indigo-200">
          <Lock className="w-5 h-5 text-indigo-400 shrink-0" />
          <span>
            Assessment marks for this course have been finalized and locked. Editing is disabled under examination integrity rules.
          </span>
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

      {/* ── 2. MARKS ENTRY GRID ──────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl overflow-hidden">
        <div className="p-5 border-b border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-sm font-bold text-white uppercase tracking-wider">
              Student Marks Register &bull; {selectedCourse?.course_code || "Course"}
            </h2>
            <p className="text-xs text-slate-400">Total Enrolled: {roster.length} students</p>
          </div>

          {!isAnyLocked && components.length > 0 && (
            <div className="flex items-center gap-3">
              <div className="flex items-center gap-2">
                <span className="text-xs text-slate-400">Component:</span>
                <select
                  value={activeCompId}
                  onChange={(e) => setActiveCompId(e.target.value)}
                  className="bg-slate-800 border border-slate-700 rounded-xl px-2.5 py-1 text-xs text-white"
                >
                  {components.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title} (Max {c.max_score})
                    </option>
                  ))}
                </select>
              </div>

              <button
                onClick={handleSaveDraft}
                disabled={saving}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-slate-700 rounded-xl text-xs font-semibold transition flex items-center gap-1.5"
              >
                <Save className="w-3.5 h-3.5" />
                {saving ? "Saving..." : "Save Draft"}
              </button>

              <button
                onClick={() => setShowLockModal(true)}
                disabled={saving || !isWeightValid}
                title={!isWeightValid ? "Weights must equal 100% to lock" : "Final Lock"}
                className="px-4 py-2 bg-rose-600 hover:bg-rose-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition flex items-center gap-1.5 shadow-lg shadow-rose-600/20"
              >
                <Lock className="w-3.5 h-3.5" />
                Final Lock Marks
              </button>
            </div>
          )}
        </div>

        {loading ? (
          <div className="py-20 text-center text-slate-400 flex flex-col items-center">
            <RefreshCw className="w-8 h-8 animate-spin text-indigo-500 mb-2" />
            <span className="text-xs">Loading Marks Roster...</span>
          </div>
        ) : roster.length === 0 ? (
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
                  {components.map((comp) => (
                    <th key={comp.id} className="py-3 px-4 font-semibold text-center">
                      {comp.title}
                      <span className="block text-[9px] text-slate-500 font-normal">
                        Max {comp.max_score} ({comp.weight_percent}%)
                      </span>
                    </th>
                  ))}
                  <th className="py-3 px-4 font-semibold text-right">Weighted Total (100)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {roster.map((stu) => (
                  <tr key={stu.student_id} className="hover:bg-slate-800/30 transition">
                    <td className="py-3 px-4 font-mono font-bold text-indigo-400">
                      {stu.roll_number}
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-200">
                      {stu.name}
                    </td>
                    {components.map((comp) => {
                      const scoreVal = editScores[stu.student_id]?.[comp.id] ?? "";
                      const stuComp = stu.components.find((sc) => sc.component_id === comp.id);
                      const isLockedCell = stuComp && ["LOCKED", "MODERATED", "PUBLISHED"].includes(stuComp.state);

                      return (
                        <td key={comp.id} className="py-2 px-3 text-center">
                          <input
                            type="number"
                            min="0"
                            max={comp.max_score}
                            step="0.5"
                            disabled={isLockedCell || isAnyLocked}
                            value={scoreVal}
                            onChange={(e) => handleScoreChange(stu.student_id, comp.id, e.target.value)}
                            placeholder="—"
                            className="w-16 bg-slate-800 border border-slate-700 disabled:opacity-60 disabled:bg-slate-900 rounded-lg px-2 py-1 text-center font-mono text-xs text-white focus:outline-none focus:ring-1 focus:ring-indigo-500"
                          />
                        </td>
                      );
                    })}
                    <td className="py-3 px-4 text-right font-mono font-bold text-emerald-400">
                      {stu.preview_total}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── MODAL: ADD COMPONENT ─────────────────────────────────────────── */}
      {showCompModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <button
              onClick={() => setShowCompModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
            >
              <X className="w-5 h-5" />
            </button>

            <h3 className="text-base font-bold text-white mb-4">Add Assessment Component</h3>

            <form onSubmit={handleCreateComponent} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Component Title *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Continuous Assessment Test 1"
                  value={newComp.title}
                  onChange={(e) => setNewComp({ ...newComp, title: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                    Component Type *
                  </label>
                  <select
                    value={newComp.component_type}
                    onChange={(e) => setNewComp({ ...newComp, component_type: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                  >
                    <option value="INTERNAL">INTERNAL</option>
                    <option value="PRACTICAL">PRACTICAL</option>
                    <option value="END_SEM">END_SEM</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                    Max Marks *
                  </label>
                  <input
                    type="number"
                    min="1"
                    required
                    value={newComp.max_score}
                    onChange={(e) => setNewComp({ ...newComp, max_score: e.target.value })}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Weight Percent (%) *
                </label>
                <input
                  type="number"
                  min="1"
                  max="100"
                  required
                  value={newComp.weight_percent}
                  onChange={(e) => setNewComp({ ...newComp, weight_percent: e.target.value })}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                />
                <span className="text-[10px] text-slate-500 mt-1 block">
                  Remaining available weight: {Math.max(0, 100 - totalWeight)}%
                </span>
              </div>

              <button
                type="submit"
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
              >
                Save Assessment Component
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: LOCK CONFIRMATION ─────────────────────────────────────── */}
      {showLockModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl relative">
            <div className="w-12 h-12 rounded-full bg-rose-500/20 text-rose-400 flex items-center justify-center mx-auto mb-4 border border-rose-500/30">
              <Lock className="w-6 h-6" />
            </div>

            <h3 className="text-lg font-bold text-white text-center mb-2">Confirm Final Mark Lock</h3>
            <p className="text-xs text-slate-300 text-center leading-relaxed mb-6">
              Are you sure you want to lock marks for <strong>{selectedCourse?.course_code}</strong>?
              Once locked, marks become immutable and are forwarded directly to the Controller of Examinations for moderation and SGPA computation.
              Unlock requires formal written authorization from the Academic Office.
            </p>

            <div className="flex gap-3">
              <button
                onClick={() => setShowLockModal(false)}
                className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
              >
                Cancel
              </button>
              <button
                onClick={handleFinalLock}
                className="flex-1 py-2.5 bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs font-bold transition shadow-lg shadow-rose-600/30"
              >
                Confirm & Lock
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
