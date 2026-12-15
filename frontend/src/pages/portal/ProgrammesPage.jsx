/**
 * frontend/src/pages/portal/ProgrammesPage.jsx
 * TUKE MAIS Degree Programmes & 4-Semester (200-Credit) Curriculum Browser.
 */
import React, { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import {
  GraduationCap, Award, BookOpen, Layers, CheckCircle2,
  ChevronDown, ChevronRight, ArrowRight, ShieldCheck
} from "lucide-react";
import { apiRequest } from "../../api/client";

export default function ProgrammesPage() {
  const [programmes, setProgrammes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedProg, setSelectedProg] = useState(null);

  useEffect(() => {
    fetchProgrammes();
  }, []);

  const fetchProgrammes = async () => {
    setLoading(true);
    try {
      const res = await apiRequest("/api/academics/public/programs", { skipAuthRedirect: true });
      const list = res.programmes || res.programs || [];
      setProgrammes(list);
      if (list.length > 0) setSelectedProg(list[0]);
    } catch {
      // Quiet fail
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-5">
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2.5 py-0.5 text-[11px] font-bold rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                ACADEMIC ACCREDITATION
              </span>
              <h1 className="text-xl font-bold text-white tracking-wide">Study Programmes & Curriculum</h1>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Accredited 2-Year (4-Semester) Masters & Degree Pathways • 200 Total Credits (20 ECTS / Course)
            </p>
          </div>
          <div className="flex items-center gap-3 text-xs">
            <span className="px-3 py-1.5 rounded-xl bg-slate-800 border border-slate-700 text-slate-300">
              Total Credits: <span className="text-emerald-400 font-bold">200 ECTS</span>
            </span>
            <span className="px-3 py-1.5 rounded-xl bg-slate-800 border border-slate-700 text-slate-300">
              Annual Limit: <span className="text-amber-400 font-bold">5 Courses / Year</span>
            </span>
          </div>
        </div>

        {/* Programme Selection Buttons */}
        <div className="flex flex-wrap gap-2">
          {programmes.map((p) => {
            const active = selectedProg?.id === p.id;
            return (
              <button
                key={p.id}
                onClick={() => setSelectedProg(p)}
                className={`px-4 py-2 rounded-xl text-xs font-semibold border transition ${
                  active
                    ? "bg-indigo-600 border-indigo-500 text-white shadow-lg shadow-indigo-600/30"
                    : "bg-slate-800/80 border-slate-700 text-slate-300 hover:bg-slate-800"
                }`}
              >
                {p.code} - {p.name}
              </button>
            );
          })}
        </div>
      </div>

      {/* Curriculum View */}
      {loading ? (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-12 text-center text-slate-400">
          <div className="w-8 h-8 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-xs">Loading curriculum tree...</p>
        </div>
      ) : selectedProg ? (
        <div className="space-y-6">
          {/* Programme Summary Card */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <span className="text-[11px] text-slate-400">Degree Qualification</span>
              <div className="text-sm font-bold text-white mt-0.5">{selectedProg.degree_level || "Master of Science (Ing.)"}</div>
            </div>
            <div>
              <span className="text-[11px] text-slate-400">Standard Duration</span>
              <div className="text-sm font-bold text-indigo-400 mt-0.5">2 Academic Years (4 Semesters)</div>
            </div>
            <div>
              <span className="text-[11px] text-slate-400">Graduation Requirement</span>
              <div className="text-sm font-bold text-emerald-400 mt-0.5">200 ECTS Credits (10 Courses)</div>
            </div>
            <div>
              <span className="text-[11px] text-slate-400">Teaching Language</span>
              <div className="text-sm font-bold text-slate-200 mt-0.5">Slovak / English (SK / EN)</div>
            </div>
          </div>

          {/* 4 Semesters Grid */}
          <div className="space-y-4">
            {Object.entries(selectedProg.curriculum || {}).map(([semName, coursesList], idx) => (
              <div key={semName} className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl">
                <div className="flex items-center justify-between border-b border-slate-800/80 pb-3 mb-4">
                  <div className="flex items-center gap-2">
                    <span className="w-6 h-6 rounded-full bg-indigo-500/20 text-indigo-400 font-bold text-xs flex items-center justify-center">
                      {idx + 1}
                    </span>
                    <h3 className="text-sm font-bold text-white">{semName}</h3>
                  </div>
                  <span className="text-xs font-semibold px-2.5 py-1 rounded-lg bg-slate-800 border border-slate-700 text-indigo-300">
                    {coursesList.length * 20} ECTS Credits ({coursesList.length} Courses)
                  </span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                  {coursesList.map((c) => (
                    <div
                      key={c.id}
                      className="p-3.5 bg-slate-800/50 border border-slate-700/60 rounded-xl space-y-2 hover:border-slate-600 transition"
                    >
                      <div className="flex items-start justify-between">
                        <span className="font-mono text-xs font-bold text-indigo-300">{c.code}</span>
                        <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded ${
                          c.course_type === "CORE" ? "bg-amber-500/10 text-amber-300" : "bg-emerald-500/10 text-emerald-300"
                        }`}>
                          {c.course_type}
                        </span>
                      </div>
                      <div className="text-xs font-medium text-slate-200 line-clamp-1">{c.title}</div>
                      <div className="flex items-center justify-between text-[11px] text-slate-400 pt-1">
                        <span>{c.credits} Credits</span>
                        {c.prerequisite_code && (
                          <span className="text-[10px] text-amber-400">Prereq: {c.prerequisite_code}</span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
