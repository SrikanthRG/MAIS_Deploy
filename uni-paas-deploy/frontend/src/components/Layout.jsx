/**
 * frontend/src/components/Layout.jsx
 * Responsive Application Shell with Role-Filtered Navigation, Topbar, Security Controls,
 * Impersonation Banner, Notification Center, Global Search, and Mounted AI Assistant.
 */
import React, { useState, useEffect, useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  User, LayoutDashboard, BookOpen, Award, CreditCard,
  CalendarCheck, ClipboardList, UserCheck, GraduationCap,
  Calendar, FileCheck, ShieldCheck, Users, Shield, List,
  Activity, Menu, X, LogOut, KeyRound, Building2, Bell,
  Search, Globe, AlertTriangle, Clock
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../api/client";
import StatusBadge from "./StatusBadge";
import MfaSetupModal from "./MfaSetupModal";
import AiAssistantWidget from "./AiAssistantWidget";

export default function Layout({ children }) {
  const { user, role, logout } = useAuth();
  const { lang, toggleLanguage, t } = useLanguage();
  const location = useLocation();
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [mfaModalOpen, setMfaModalOpen] = useState(false);

  // Notifications State
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifOpen, setNotifOpen] = useState(false);
  const notifRef = useRef(null);

  // Global Search State
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState(null);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const searchRef = useRef(null);

  // Impersonation State
  const [impersonation, setImpersonation] = useState(() => {
    try {
      const stored = sessionStorage.getItem("mais_impersonation");
      return stored ? JSON.parse(stored) : null;
    } catch {
      return null;
    }
  });

  const userRole = (role || user?.role || "STUDENT").toUpperCase();
  const profilePath =
    userRole === "STUDENT" ? "/student/profile" :
    userRole === "LECTURER" ? "/lecturer/profile" :
    userRole === "ACADEMIC_OFFICE" ? "/academic-office/profile" :
    userRole === "ID_ADMIN" ? "/admin/profile" : "/profile";

  const ROLE_NAV_ITEMS = {
    STUDENT: [
      { label: t("nav_dashboard", "Dashboard"), path: "/student/dashboard", icon: LayoutDashboard },
      { label: t("nav_profile", "My Profile"), path: "/student/profile", icon: User },
      { label: t("nav_academics", "Academics"), path: "/student/academics", icon: BookOpen },
      { label: t("nav_my_calendar", "My Calendar"), path: "/student/calendar", icon: Calendar },
      { label: t("nav_exams", "Exams & Results"), path: "/student/exams", icon: Award },
      { label: t("nav_fees", "Fees & Requests"), path: "/student/fees", icon: CreditCard },
    ],
    LECTURER: [
      { label: t("nav_profile", "My Profile"), path: "/lecturer/profile", icon: User },
      { label: t("nav_courses", "My Courses"), path: "/lecturer/courses", icon: BookOpen },
      { label: t("nav_scheduler", "Class Scheduler"), path: "/lecturer/scheduler", icon: CalendarCheck },
      { label: t("nav_my_calendar", "My Calendar"), path: "/lecturer/calendar", icon: Calendar },
      { label: t("nav_attendance", "Attendance"), path: "/lecturer/attendance", icon: UserCheck },
      { label: t("nav_assessments", "Assessments"), path: "/lecturer/assessments", icon: ClipboardList },
      { label: t("nav_advising", "Advising"), path: "/lecturer/advising", icon: Users },
    ],
    ACADEMIC_OFFICE: [
      { label: t("nav_profile", "My Profile"), path: "/academic-office/profile", icon: User },
      { label: t("nav_programs", "Programs & Structure"), path: "/academic-office/programs", icon: GraduationCap },
      { label: t("nav_enrollment", "Enrollment & Timetables"), path: "/academic-office/enrollment", icon: Calendar },
      { label: t("nav_scheduler", "Class Scheduler"), path: "/academic-office/scheduler", icon: CalendarCheck },
      { label: t("nav_exam_control", "Exam Control"), path: "/academic-office/exam-control", icon: FileCheck },
      { label: t("nav_verification", "Verification & Reports"), path: "/academic-office/verification", icon: ShieldCheck },
    ],
    ID_ADMIN: [
      { label: t("nav_profile", "My Profile"), path: "/admin/profile", icon: User },
      { label: t("nav_users", "User Directory"), path: "/admin/users", icon: Users },
      { label: t("nav_roles", "Role & Access Matrix"), path: "/admin/roles", icon: Shield },
      { label: t("nav_audit", "Session & Audit Logs"), path: "/admin/audit", icon: List },
      { label: t("nav_health", "System Health"), path: "/admin/health", icon: Activity },
    ],
  };

  const navItems = ROLE_NAV_ITEMS[userRole] || [];

  // Fetch Notifications periodically
  useEffect(() => {
    const fetchNotifs = async () => {
      try {
        const res = await apiRequest("/api/notifications");
        setNotifications(res.notifications || []);
        setUnreadCount(res.unread_count || 0);
      } catch {
        // Quiet fail on offline
      }
    };
    fetchNotifs();
    const interval = setInterval(fetchNotifs, 30000);
    return () => clearInterval(interval);
  }, []);

  const handleMarkAllRead = async () => {
    try {
      await apiRequest("/api/notifications/mark-all-read", { method: "POST" });
      setUnreadCount(0);
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: 1 })));
    } catch {
      // Ignored
    }
  };

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!searchQuery.trim() || searchQuery.length < 2) return;
    setSearchLoading(true);
    setSearchOpen(true);
    try {
      const res = await apiRequest(`/api/search?q=${encodeURIComponent(searchQuery)}`);
      setSearchResults(res.results || {});
    } catch {
      setSearchResults({ courses: [], rooms: [], notices: [] });
    } finally {
      setSearchLoading(false);
    }
  };

  const handleExitImpersonation = async () => {
    try {
      await apiRequest("/api/iam/impersonate/stop", {
        method: "POST",
        body: { session_token: impersonation?.session_token },
      });
      sessionStorage.removeItem("mais_impersonation");
      window.location.href = "/admin/users";
    } catch {
      sessionStorage.removeItem("mais_impersonation");
      window.location.href = "/login";
    }
  };

  // Close search/notifs when clicking outside
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (notifRef.current && !notifRef.current.contains(e.target)) {
        setNotifOpen(false);
      }
      if (searchRef.current && !searchRef.current.contains(e.target)) {
        setSearchOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col font-sans antialiased text-slate-100 selection:bg-indigo-500 selection:text-white">
      {/* ── IMPERSONATION BANNER ────────────────────────────────────────── */}
      {impersonation && (
        <div className="bg-amber-500/90 text-slate-950 px-4 py-2 text-xs font-semibold flex items-center justify-between shadow-md z-50">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-slate-950 shrink-0" />
            <span>
              {t("impersonating_banner", "Impersonation Active: Viewing system as")}{" "}
              <strong className="underline text-amber-100">{impersonation.target_user?.username}</strong> (
              {impersonation.target_user?.role}). All mutations are audited.
            </span>
          </div>
          <button
            onClick={handleExitImpersonation}
            className="px-2.5 py-1 bg-amber-600 hover:bg-amber-500 text-white font-medium rounded transition"
          >
            {t("exit_impersonation", "Exit Impersonation")}
          </button>
        </div>
      )}

      <div className="flex-1 flex overflow-hidden">
        {/* ── DESKTOP SIDEBAR ──────────────────────────────────────────── */}
        <aside className="hidden lg:flex flex-col w-64 bg-slate-900 border-r border-slate-800 shrink-0">
          <div className="p-5 border-b border-slate-800 flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center font-bold">
              <Building2 className="w-5 h-5 text-indigo-400" />
            </div>
            <div>
              <h1 className="text-sm font-bold text-white tracking-wide">TUKE Košice</h1>
              <p className="text-[10px] uppercase tracking-wider text-slate-400 font-medium">MAIS Campus Portal</p>
            </div>
          </div>

          {/* Role Navigation Links */}
          <nav className="flex-1 p-4 space-y-1.5 overflow-y-auto">
            <div className="px-3 py-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
              {userRole.replace("_", " ")} PORTAL
            </div>
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname.startsWith(item.path) || (location.pathname === "/profile" && item.path.endsWith("/profile"));
              return (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all duration-150 ${
                    isActive
                      ? "bg-indigo-600 text-white shadow-lg shadow-indigo-600/20 font-semibold"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
                  }`}
                >
                  <Icon className={`w-4 h-4 ${isActive ? "text-white" : "text-slate-400"}`} />
                  <span>{item.label}</span>
                </Link>
              );
            })}

            <div className="pt-4 mt-4 border-t border-slate-800/80 px-3 py-1 text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
              CAMPUS DIRECTORY
            </div>
            {[
              { label: "Study Programmes", path: "/directory/programs", icon: GraduationCap },
              { label: "Courses", path: "/directory/courses", icon: BookOpen },
              { label: "Rooms & Labs", path: "/directory/rooms", icon: Building2 },
              { label: "Timetables", path: "/directory/timetables", icon: Clock },
              { label: "School Calendar", path: "/directory/calendar", icon: Calendar },
            ].map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname === item.path;
              return (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-medium transition-all ${
                    isActive
                      ? "bg-slate-800 text-indigo-400 font-semibold border border-indigo-500/30"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50"
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 ${isActive ? "text-indigo-400" : "text-slate-400"}`} />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          {/* User Card in Sidebar Footer */}
          <Link
            to={profilePath}
            className="p-4 border-t border-slate-800 bg-slate-900/40 hover:bg-slate-800/60 transition block group"
            title="View Academic & Civil Profile"
          >
            <div className="flex items-center gap-3 mb-2">
              <div className="w-9 h-9 rounded-full bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-xs font-bold text-indigo-400 group-hover:scale-105 transition">
                {user?.full_name ? user.full_name.slice(0, 2).toUpperCase() : "U"}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-xs font-semibold text-slate-200 truncate group-hover:text-indigo-300 transition">{user?.full_name || "Campus User"}</p>
                <p className="text-[10px] text-slate-400 font-mono truncate">{user?.email || ""}</p>
              </div>
            </div>
            <div className="flex items-center justify-between text-[11px] text-slate-400 pt-1">
              <span>Role:</span>
              <span className="font-semibold text-indigo-400">{userRole}</span>
            </div>
          </Link>
        </aside>

        {/* ── MOBILE DRAWER MODAL ──────────────────────────────────────── */}
        {mobileDrawerOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <div
              className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm"
              onClick={() => setMobileDrawerOpen(false)}
            />
            <div className="relative w-72 max-w-[80vw] bg-slate-900 border-r border-slate-800 flex flex-col z-10">
              <div className="p-4 border-b border-slate-800 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Building2 className="w-5 h-5 text-indigo-400" />
                  <span className="font-bold text-sm text-white">TUKE MAIS</span>
                </div>
                <button
                  onClick={() => setMobileDrawerOpen(false)}
                  className="text-slate-400 hover:text-white p-1"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
                <div className="px-3 py-1 text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
                  {userRole.replace("_", " ")}
                </div>
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const isActive = location.pathname.startsWith(item.path);
                  return (
                    <Link
                      key={item.path}
                      to={item.path}
                      onClick={() => setMobileDrawerOpen(false)}
                      className={`flex items-center gap-3 px-3 py-2 rounded-xl text-sm font-medium transition ${
                        isActive
                          ? "bg-indigo-600 text-white"
                          : "text-slate-300 hover:text-white hover:bg-slate-800"
                      }`}
                    >
                      <Icon className="w-4 h-4" />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}

                <div className="pt-3 mt-3 border-t border-slate-800 px-3 py-1 text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
                  Campus Directory
                </div>
                {[
                  { label: "Study Programmes", path: "/directory/programs", icon: GraduationCap },
                  { label: "Courses", path: "/directory/courses", icon: BookOpen },
                  { label: "Rooms & Labs", path: "/directory/rooms", icon: Building2 },
                  { label: "Timetables", path: "/directory/timetables", icon: Clock },
                  { label: "School Calendar", path: "/directory/calendar", icon: Calendar },
                ].map((item) => {
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.path}
                      to={item.path}
                      onClick={() => setMobileDrawerOpen(false)}
                      className="flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-medium text-slate-300 hover:text-white hover:bg-slate-800"
                    >
                      <Icon className="w-4 h-4 text-slate-400" />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </nav>

              <div className="p-4 border-t border-slate-800 space-y-2">
                <button
                  onClick={toggleLanguage}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 text-xs bg-slate-800 text-slate-200 rounded-lg hover:bg-slate-700"
                >
                  <Globe className="w-3.5 h-3.5" />
                  <span>Language: {lang.toUpperCase()}</span>
                </button>
                <button
                  onClick={() => {
                    setMobileDrawerOpen(false);
                    setMfaModalOpen(true);
                  }}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 text-xs bg-slate-800 text-slate-200 rounded-lg hover:bg-slate-700"
                >
                  <KeyRound className="w-3.5 h-3.5" />
                  <span>Security / MFA</span>
                </button>
                <button
                  onClick={logout}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 text-xs bg-red-500/10 text-red-400 border border-red-500/30 rounded-lg hover:bg-red-500/20"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span>Sign Out</span>
                </button>
              </div>
            </div>
          </div>
        )}

        {/* ── MAIN CONTENT SHELL ───────────────────────────────────────── */}
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
          {/* Topbar Header */}
          <header className="h-16 bg-slate-900/80 backdrop-blur-md border-b border-slate-800 px-4 lg:px-8 flex items-center justify-between shrink-0 gap-4">
            <div className="flex items-center gap-3 min-w-0">
              <button
                onClick={() => setMobileDrawerOpen(true)}
                className="lg:hidden p-2 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition"
              >
                <Menu className="w-5 h-5" />
              </button>

              {/* Institution Title */}
              <div className="hidden sm:block">
                <h2 className="text-xs font-bold text-white tracking-wide truncate">
                  {t("university_name", "Technical University of Košice")}
                </h2>
                <p className="text-[10px] text-slate-400 truncate">
                  {t("faculty_name", "Faculty of Electrical Engineering & Informatics")}
                </p>
              </div>
            </div>

            {/* Global Search Bar */}
            <div className="flex-1 max-w-md relative" ref={searchRef}>
              <form onSubmit={handleSearch} className="relative">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onFocus={() => searchResults && setSearchOpen(true)}
                  placeholder={t("search_placeholder", "Search courses, rooms, notices...")}
                  className="w-full bg-slate-800/80 border border-slate-700/80 rounded-xl pl-9 pr-4 py-1.5 text-xs text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition"
                />
              </form>

              {/* Search Results Dropdown */}
              {searchOpen && searchResults && (
                <div className="absolute left-0 right-0 mt-2 bg-slate-900 border border-slate-800 rounded-xl shadow-2xl z-50 p-3 max-h-80 overflow-y-auto space-y-3">
                  <div className="flex items-center justify-between pb-1 border-b border-slate-800 text-[11px] font-semibold text-slate-400 uppercase">
                    <span>Search Results</span>
                    <button onClick={() => setSearchOpen(false)} className="hover:text-white">&times;</button>
                  </div>

                  {searchResults.courses?.length > 0 && (
                    <div>
                      <div className="text-[10px] font-bold text-indigo-400 uppercase mb-1">Courses</div>
                      {searchResults.courses.map((c) => (
                        <Link
                          key={c.id}
                          to={`/courses/${c.id}`}
                          onClick={() => setSearchOpen(false)}
                          className="block p-1.5 rounded-lg hover:bg-slate-800 text-xs text-slate-200"
                        >
                          <span className="font-mono font-semibold text-indigo-400">{c.code}</span> &ndash; {c.title}
                        </Link>
                      ))}
                    </div>
                  )}

                  {searchResults.rooms?.length > 0 && (
                    <div>
                      <div className="text-[10px] font-bold text-indigo-400 uppercase mb-1">Rooms & Labs</div>
                      {searchResults.rooms.map((r) => (
                        <Link
                          key={r.id}
                          to={`/directory/rooms`}
                          onClick={() => setSearchOpen(false)}
                          className="block p-1.5 rounded-lg hover:bg-slate-800 text-xs text-slate-200"
                        >
                          <span className="font-semibold text-slate-100">{r.room_code || r.name}</span> ({r.building || "Campus"})
                        </Link>
                      ))}
                    </div>
                  )}

                  {searchResults.notices?.length > 0 && (
                    <div>
                      <div className="text-[10px] font-bold text-indigo-400 uppercase mb-1">Notices</div>
                      {searchResults.notices.map((n) => (
                        <div key={n.id} className="p-1.5 rounded-lg bg-slate-800/40 text-xs text-slate-300">
                          <div className="font-medium text-white">{n.title}</div>
                          <div className="text-[10px] text-slate-400 truncate">{n.content}</div>
                        </div>
                      ))}
                    </div>
                  )}

                  {(!searchResults.courses?.length && !searchResults.rooms?.length && !searchResults.notices?.length) && (
                    <p className="text-xs text-slate-500 py-3 text-center">No matching campus records found.</p>
                  )}
                </div>
              )}
            </div>

            {/* Right Action Icons */}
            <div className="flex items-center gap-2">
              {/* Role-Guarded Class Scheduler Shortcut */}
              {(userRole === "LECTURER" || userRole === "ACADEMIC_OFFICE") && (
                <Link
                  to={userRole === "ACADEMIC_OFFICE" ? "/academic-office/scheduler" : "/lecturer/scheduler"}
                  className="hidden md:inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg transition shadow-md shadow-indigo-600/20"
                >
                  <Calendar className="w-3.5 h-3.5" />
                  <span>Book Class / Exam</span>
                </Link>
              )}

              {/* Language Switcher */}
              <button
                onClick={toggleLanguage}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg border border-slate-700 transition"
                title="Switch Language (EN / SK)"
              >
                <Globe className="w-3.5 h-3.5 text-indigo-400" />
                <span>{lang.toUpperCase()}</span>
              </button>

              {/* Notification Bell */}
              <div className="relative" ref={notifRef}>
                <button
                  onClick={() => setNotifOpen(!notifOpen)}
                  className="relative p-2 text-slate-300 hover:text-white hover:bg-slate-800 rounded-lg transition"
                  title="Notifications"
                >
                  <Bell className="w-4 h-4" />
                  {unreadCount > 0 && (
                    <span className="absolute top-1 right-1 w-2 h-2 rounded-full bg-indigo-500 ring-2 ring-slate-900" />
                  )}
                </button>

                {/* Notifications Dropdown */}
                {notifOpen && (
                  <div className="absolute right-0 mt-2 w-80 bg-slate-900 border border-slate-800 rounded-xl shadow-2xl z-50 p-3">
                    <div className="flex items-center justify-between pb-2 mb-2 border-b border-slate-800">
                      <span className="text-xs font-bold text-white">
                        {t("notifications", "Notifications")} {unreadCount > 0 && `(${unreadCount})`}
                      </span>
                      {unreadCount > 0 && (
                        <button
                          onClick={handleMarkAllRead}
                          className="text-[10px] text-indigo-400 hover:text-indigo-300"
                        >
                          {t("mark_all_read", "Mark all read")}
                        </button>
                      )}
                    </div>
                    <div className="max-h-64 overflow-y-auto space-y-2">
                      {notifications.length === 0 ? (
                        <p className="text-xs text-slate-500 py-4 text-center">
                          {t("no_notifications", "No notifications")}
                        </p>
                      ) : (
                        notifications.map((n) => (
                          <div
                            key={n.id}
                            className={`p-2.5 rounded-lg text-xs transition ${
                              n.is_read ? "bg-slate-800/40 text-slate-400" : "bg-indigo-950/40 border border-indigo-800/40 text-slate-200"
                            }`}
                          >
                            <div className="font-semibold text-slate-200 mb-0.5">{n.title}</div>
                            <div className="text-[11px] leading-relaxed text-slate-400">{n.body}</div>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </div>

              {/* Profile Shortcut */}
              <Link
                to={profilePath}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg border border-slate-700 transition shadow-sm"
                title="View Academic & Civil Profile"
              >
                <User className="w-3.5 h-3.5 text-indigo-400" />
                <span className="hidden md:inline">Profile</span>
              </Link>

              {/* MFA / Security */}
              <button
                onClick={() => setMfaModalOpen(true)}
                className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg border border-slate-700 transition shadow-sm"
                title="Configure Two-Factor Authentication"
              >
                <KeyRound className="w-3.5 h-3.5 text-indigo-400" />
                <span className="hidden md:inline">Security / MFA</span>
              </button>

              {/* Logout */}
              <button
                onClick={logout}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border border-rose-500/30 rounded-lg transition"
                title="Terminate Active Session"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Logout</span>
              </button>
            </div>
          </header>

          {/* Scrollable Page Body */}
          <main className="flex-1 overflow-y-auto p-4 lg:p-8 bg-slate-950">
            {children}
          </main>
        </div>
      </div>

      {/* ── SECURITY / MFA MODAL ────────────────────────────────────────── */}
      {mfaModalOpen && (
        <MfaSetupModal
          isOpen={mfaModalOpen}
          onClose={() => setMfaModalOpen(false)}
        />
      )}

      {/* ── EMBEDDED AI ASSISTANT WIDGET ─────────────────────────────────── */}
      <AiAssistantWidget />
    </div>
  );
}
