/**
 * frontend/src/pages/portal/CoursesPage.jsx
 * TUKE MAIS Course Catalog with Basic & Advanced Search,
 * WT/ST Term Filters, 20 ECTS Standardization, and Links to LMS Course Spaces.
 */
import React, { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import {
  BookOpen, Search, Filter, ExternalLink, Award,
  CheckCircle, ArrowRight, Layers, GraduationCap
} from "lucide-react";
import { apiRequest } from "../../api/client";

export default function CoursesPage() {
  const [courses, setCourses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [termFilter, setTermFilter] = useState("ALL");
  const [yearFilter, setYearFilter] = useState("ALL");
  const [typeFilter, setTypeFilter] = useState("ALL");

  useEffect(() => {
    fetchCourses();
  }, [termFilter, yearFilter, typeFilter]);

  const fetchCourses = async () => {
    setLoading(true);
    try {
      const q = new URLSearchParams();
      if (termFilter !== "ALL") q.append("term", termFilter);
      if (yearFilter !== "ALL") q.append("academic_year", yearFilter);
      if (typeFilter !== "ALL") q.append("course_type", typeFilter);
      const res = await apiRequest(`/api/academics/public/courses?${q.toString()}`, { skipAuthRedirect: true });
      setCourses(res.courses || []);
    } catch {
      // Quiet fail
    } finally {
      setLoading(false);
    }
  };

  const filteredCourses = courses.filter((c) => {
    if (!search) return true;
    const s = search.toLowerCase();
    return (
      (c.code || "").toLowerCase().includes(s) ||
      (c.title || "").toLowerCase().includes(s) ||
      (c.abbreviation || "").toLowerCase().includes(s)
    );
  });

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-5">
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2.5 py-0.5 text-[11px] font-bold rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                ACADEMIC CURRICULUM
              </span>
              <h1 className="text-xl font-bold text-white tracking-wide">Course Directory</h1>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Standardized 20 ECTS Credit Courses across 4 Semesters (2-Year Degree Structure)
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold px-3 py-1.5 rounded-xl bg-slate-800 border border-slate-700 text-slate-300">
              Total Courses: <span className="text-indigo-400 font-bold">{courses.length}</span>
            </span>
          </div>
        </div>

        {/* Filters */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">Search Course</label>
            <div className="relative">
              <input
                type="text"
                placeholder="Search code or title (e.g. INF101)..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full bg-slate-800 border border-slate-700 text-xs text-slate-200 rounded-lg pl-8 pr-3 py-1.5 focus:outline-none focus:border-indigo-500"
              />
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">Term (WT / ST)</label>
            <select
              value={termFilter}
              onChange={(e) => setTermFilter(e.target.value)}
              className="w-full bg-slate-800 border border-slate-700 text-xs text-slate-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-indigo-500"
            >
              <option value="ALL">All Terms</option>
              <option value="WT">Winter Term (WT)</option>
              <option value="ST">Summer Term (ST)</option>
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">Academic Year</label>
            <select
              value={yearFilter}
              onChange={(e) => setYearFilter(e.target.value)}
              className="w-full bg-slate-800 border border-slate-700 text-xs text-slate-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-indigo-500"
            >
              <option value="ALL">All Academic Years</option>
              <option value="2026/2027">Year 1 (2026/2027)</option>
              <option value="2027/2028">Year 2 (2027/2028)</option>
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">Type</label>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="w-full bg-slate-800 border border-slate-700 text-xs text-slate-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-indigo-500"
            >
              <option value="ALL">All Course Types</option>
              <option value="CORE">Compulsory (Core)</option>
              <option value="ELECTIVE">Elective</option>
              <option value="OPEN_ELECTIVE">Open Elective</option>
            </select>
          </div>
        </div>
      </div>

      {/* Course List */}
      {loading ? (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-12 text-center text-slate-400">
          <div className="w-8 h-8 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-xs">Loading course catalog...</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredCourses.map((c) => (
            <div
              key={c.id}
              className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-xl p-5 shadow-lg transition flex flex-col justify-between"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm font-bold text-indigo-400">{c.code}</span>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-indigo-500/10 text-indigo-300 border border-indigo-500/20">
                        {c.credits} ECTS
                      </span>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                        {c.term}
                      </span>
                    </div>
                    <h3 className="text-sm font-semibold text-white mt-1.5">{c.title}</h3>
                  </div>
                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded ${
                    c.course_type === "CORE"
                      ? "bg-amber-500/10 text-amber-400 border border-amber-500/20"
                      : c.course_type === "OPEN_ELECTIVE"
                      ? "bg-cyan-500/10 text-cyan-400 border border-cyan-500/20"
                      : "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
                  }`}>
                    {c.course_type === "OPEN_ELECTIVE" ? "OPEN ELECTIVE" : c.course_type}
                  </span>
                </div>

                <div className="mt-3 space-y-1.5 text-xs text-slate-400">
                  <div className="flex justify-between">
                    <span>Academic Year:</span>
                    <span className="text-slate-200">{c.academic_year || "2026/2027"}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>Language:</span>
                    <span className="text-slate-200">{c.language || "SK"}</span>
                  </div>
                  {c.prerequisite_code && (
                    <div className="flex justify-between items-center bg-slate-800/60 p-1.5 rounded-lg border border-slate-700/50 mt-2">
                      <span className="text-slate-400 text-[11px]">Prerequisite:</span>
                      <span className="font-mono text-xs font-semibold text-amber-300">{c.prerequisite_code}</span>
                    </div>
                  )}
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between">
                <span className="text-[11px] text-slate-500">Capacity: {c.capacity} students</span>
                <Link
                  to={`/courses/${c.id}`}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-400 hover:text-indigo-300 transition"
                >
                  <span>Moodle LMS Space</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
