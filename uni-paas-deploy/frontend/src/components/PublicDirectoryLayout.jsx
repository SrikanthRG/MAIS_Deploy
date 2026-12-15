/**
 * frontend/src/components/PublicDirectoryLayout.jsx
 * Public Campus Directory Shell (Unauthenticated Guest Navigation + Authenticated Portal Wrapper).
 * When authenticated, wraps <Outlet /> inside <Layout> so users keep their role sidebar.
 * When unauthenticated, renders a clean TUKE Campus Directory header with tabs for:
 * Study Programmes, Courses, Rooms & Labs, Timetables, and School Calendar.
 */
import React from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import {
  Building2, GraduationCap, BookOpen, Calendar, Clock, LogIn, ShieldCheck, Globe
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import Layout from "./Layout";

const DIRECTORY_TABS = [
  { label: "Study Programmes", path: "/directory/programs", icon: GraduationCap },
  { label: "Courses", path: "/directory/courses", icon: BookOpen },
  { label: "Rooms & Labs", path: "/directory/rooms", icon: Building2 },
  { label: "Timetables", path: "/directory/timetables", icon: Clock },
  { label: "School Calendar", path: "/directory/calendar", icon: Calendar },
  { label: "External Degree Verification", path: "/verify", icon: ShieldCheck },
];

export default function PublicDirectoryLayout({ children }) {
  const { isAuthenticated, loading } = useAuth();
  const { lang, toggleLanguage } = useLanguage();
  const location = useLocation();

  if (!loading && isAuthenticated) {
    return <Layout>{children || <Outlet />}</Layout>;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans antialiased selection:bg-indigo-500 selection:text-white">
      {/* Top Institutional Header */}
      <header className="sticky top-0 z-40 bg-slate-900/95 backdrop-blur-md border-b border-slate-800">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="h-16 flex items-center justify-between gap-4">
            <Link to="/directory/programs" className="flex items-center gap-3 min-w-0">
              <div className="w-9 h-9 rounded-xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center shrink-0">
                <Building2 className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <div className="text-sm font-bold text-white tracking-wide truncate">
                  Technical University of Košice
                </div>
                <div className="text-[10px] uppercase tracking-wider text-indigo-400 font-semibold truncate">
                  TUKE MAIS &bull; Public Campus Directory
                </div>
              </div>
            </Link>

            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={toggleLanguage}
                title="Switch Language (SK / EN)"
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
              >
                <Globe className="w-3.5 h-3.5 text-indigo-400" />
                <span>{(lang || "EN").toUpperCase() === "SK" ? "SK | en" : "sk | EN"}</span>
              </button>
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white shadow-md shadow-indigo-600/20 transition"
              >
                <LogIn className="w-3.5 h-3.5" />
                <span>Portal Sign In &rarr;</span>
              </Link>
            </div>
          </div>

          {/* Directory Navigation Bar (Public Directory + External Verification only) */}
          <nav className="flex items-center gap-1.5 overflow-x-auto pb-2.5 pt-0.5">
            {DIRECTORY_TABS.map((tab) => {
              const Icon = tab.icon;
              const isActive = location.pathname === tab.path;
              return (
                <Link
                  key={tab.path}
                  to={tab.path}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition ${
                    isActive
                      ? "bg-indigo-600 text-white shadow-sm shadow-indigo-600/30"
                      : "text-slate-400 hover:text-white hover:bg-slate-800/80"
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 ${isActive ? "text-white" : "text-slate-400"}`} />
                  <span>{tab.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>
      </header>

      {/* Page Body */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {children || <Outlet />}
      </main>
    </div>
  );
}
