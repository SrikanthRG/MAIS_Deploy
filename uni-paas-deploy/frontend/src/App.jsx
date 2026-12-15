/**
 * frontend/src/App.jsx
 * Main Application Routing Matrix for Modular Academic Information System (MAIS).
 * Integrates AuthProvider, public routes, and all 4 institutional portals:
 * - Student Portal (5 Tabs: Dashboard, Profile, Academics, Exams, Fees)
 * - Lecturer Portal (5 Tabs: Profile, My Courses, Attendance, Assessments, Advising)
 * - Academic Office Portal (5 Tabs: Profile, Programs, Enrollment, Exam Control, Verification)
 * - ID Admin Portal (5 Tabs: Profile, Users, Roles, Audit, Health)
 * - TUKE MAIS Portal Directory & Timetables (4 Modes)
 * - Moodle-Inspired LMS Course Spaces (Weeks 1-12)
 */
import React from "react";
import { Routes, Route, Navigate, Outlet } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { LanguageProvider } from "./context/LanguageContext";
import ProtectedRoute from "./components/ProtectedRoute";
import Layout from "./components/Layout";
import PublicDirectoryLayout from "./components/PublicDirectoryLayout";
import InteractionGuard from "./components/InteractionGuard";

// Public Pages
import LoginPage from "./pages/auth/LoginPage";
import PublicVerifyPage from "./pages/auth/PublicVerifyPage";

// Student Portal Pages (Role 1)
import StudentDashboard from "./pages/student/StudentDashboard";
import StudentAcademics from "./pages/student/StudentAcademics";
import StudentCalendar from "./pages/student/StudentCalendar";
import StudentExams from "./pages/student/StudentExams";
import StudentFees from "./pages/student/StudentFees";

// Lecturer Portal Pages (Role 2)
import LecturerCourses from "./pages/lecturer/LecturerCourses";
import LecturerAttendance from "./pages/lecturer/LecturerAttendance";
import LecturerAssessments from "./pages/lecturer/LecturerAssessments";
import LecturerAdvising from "./pages/lecturer/LecturerAdvising";
import LecturerCalendar from "./pages/lecturer/LecturerCalendar";

// Academic Office Portal Pages (Role 3)
import AoPrograms from "./pages/academic_office/AoPrograms";
import AoEnrollment from "./pages/academic_office/AoEnrollment";
import AoExamControl from "./pages/academic_office/AoExamControl";
import AoVerification from "./pages/academic_office/AoVerification";

// ID Admin Portal Pages (Role 4)
import AdminUsers from "./pages/admin/AdminUsers";
import AdminRoles from "./pages/admin/AdminRoles";
import AdminAudit from "./pages/admin/AdminAudit";
import AdminHealth from "./pages/admin/AdminHealth";

// TUKE MAIS Portal & LMS Pages
import TimetablesPage from "./pages/portal/TimetablesPage";
import RoomsPage from "./pages/portal/RoomsPage";
import CoursesPage from "./pages/portal/CoursesPage";
import ProgrammesPage from "./pages/portal/ProgrammesPage";
import CourseSpacePage from "./pages/lms/CourseSpacePage";
// Shared Visual Scheduler & Hierarchical Calendar Pages
import ClassScheduler from "./pages/shared/ClassScheduler";
import SchoolCalendar from "./pages/shared/SchoolCalendar";
import ProfilePage from "./pages/profile/ProfilePage";

/**
 * Root Redirector: Dispatches authenticated users to their primary portal landing page.
 */
function RoleRedirect() {
  const { user, role, loading, isAuthenticated } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-100">
        <div className="w-8 h-8 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  const uRole = (role || user.role || "STUDENT").toUpperCase();
  switch (uRole) {
    case "STUDENT":
      return <Navigate to="/student/dashboard" replace />;
    case "LECTURER":
      return <Navigate to="/lecturer/courses" replace />;
    case "ACADEMIC_OFFICE":
      return <Navigate to="/academic-office/programs" replace />;
    case "ID_ADMIN":
      return <Navigate to="/admin/users" replace />;
    default:
      return <Navigate to="/student/dashboard" replace />;
  }
}

/**
 * Shell Layout Wrapper for all protected portal routes.
 */
function PortalLayoutWrapper() {
  return (
    <Layout>
      <Outlet />
    </Layout>
  );
}

export default function App() {
  return (
    <LanguageProvider>
      <InteractionGuard />
      <AuthProvider>
      <Routes>
        {/* Public Guest Endpoints */}
        <Route path="/login" element={<LoginPage />} />
        <Route path="/verify" element={<PublicVerifyPage />} />
        <Route path="/calendar" element={<Navigate to="/directory/calendar" replace />} />
        <Route path="/portal/programmes" element={<Navigate to="/directory/programs" replace />} />
        <Route path="/portal/courses" element={<Navigate to="/directory/courses" replace />} />
        <Route path="/portal/rooms" element={<Navigate to="/directory/rooms" replace />} />
        <Route path="/portal/timetables" element={<Navigate to="/directory/timetables" replace />} />

        {/* Public Campus Directory (Accessible without login; wraps in Layout when logged in) */}
        <Route element={<PublicDirectoryLayout />}>
          <Route path="/directory/programs" element={<ProgrammesPage />} />
          <Route path="/directory/courses" element={<CoursesPage />} />
          <Route path="/directory/rooms" element={<RoomsPage />} />
          <Route path="/directory/timetables" element={<TimetablesPage />} />
          <Route path="/directory/calendar" element={<SchoolCalendar mode="public" />} />
        </Route>

        {/* Protected Portals */}
        <Route element={<PortalLayoutWrapper />}>
          {/* Default Root Redirect */}
          <Route path="/" element={<RoleRedirect />} />

          {/* 1. Student Portal */}
          <Route
            path="/student/dashboard"
            element={
              <ProtectedRoute allowedRoles={["STUDENT"]}>
                <StudentDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/profile"
            element={
              <ProtectedRoute allowedRoles={["STUDENT"]}>
                <ProfilePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/academics"
            element={
              <ProtectedRoute allowedRoles={["STUDENT"]}>
                <StudentAcademics />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/calendar"
            element={
              <ProtectedRoute allowedRoles={["STUDENT"]}>
                <StudentCalendar />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/exams"
            element={
              <ProtectedRoute allowedRoles={["STUDENT"]}>
                <StudentExams />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/fees"
            element={
              <ProtectedRoute allowedRoles={["STUDENT"]}>
                <StudentFees />
              </ProtectedRoute>
            }
          />

          {/* 2. Lecturer Portal */}
          <Route
            path="/lecturer/profile"
            element={
              <ProtectedRoute allowedRoles={["LECTURER"]}>
                <ProfilePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/lecturer/courses"
            element={
              <ProtectedRoute allowedRoles={["LECTURER"]}>
                <LecturerCourses />
              </ProtectedRoute>
            }
          />
          <Route
            path="/lecturer/attendance"
            element={
              <ProtectedRoute allowedRoles={["LECTURER"]}>
                <LecturerAttendance />
              </ProtectedRoute>
            }
          />
          <Route
            path="/lecturer/assessments"
            element={
              <ProtectedRoute allowedRoles={["LECTURER"]}>
                <LecturerAssessments />
              </ProtectedRoute>
            }
          />
          <Route
            path="/lecturer/advising"
            element={
              <ProtectedRoute allowedRoles={["LECTURER"]}>
                <LecturerAdvising />
              </ProtectedRoute>
            }
          />
          <Route
            path="/lecturer/scheduler"
            element={
              <ProtectedRoute allowedRoles={["LECTURER"]}>
                <ClassScheduler />
              </ProtectedRoute>
            }
          />
          <Route
            path="/lecturer/calendar"
            element={
              <ProtectedRoute allowedRoles={["LECTURER"]}>
                <LecturerCalendar />
              </ProtectedRoute>
            }
          />

          {/* 3. Academic Office Portal */}
          <Route
            path="/academic-office/profile"
            element={
              <ProtectedRoute allowedRoles={["ACADEMIC_OFFICE"]}>
                <ProfilePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/academic-office/programs"
            element={
              <ProtectedRoute allowedRoles={["ACADEMIC_OFFICE"]}>
                <AoPrograms />
              </ProtectedRoute>
            }
          />
          <Route
            path="/academic-office/enrollment"
            element={
              <ProtectedRoute allowedRoles={["ACADEMIC_OFFICE"]}>
                <AoEnrollment />
              </ProtectedRoute>
            }
          />
          <Route
            path="/academic-office/scheduler"
            element={
              <ProtectedRoute allowedRoles={["ACADEMIC_OFFICE"]}>
                <ClassScheduler />
              </ProtectedRoute>
            }
          />
          <Route
            path="/academic-office/exam-control"
            element={
              <ProtectedRoute allowedRoles={["ACADEMIC_OFFICE"]}>
                <AoExamControl />
              </ProtectedRoute>
            }
          />
          <Route
            path="/academic-office/verification"
            element={
              <ProtectedRoute allowedRoles={["ACADEMIC_OFFICE"]}>
                <AoVerification />
              </ProtectedRoute>
            }
          />

          {/* 4. ID Admin Portal */}
          <Route
            path="/admin/profile"
            element={
              <ProtectedRoute allowedRoles={["ID_ADMIN"]}>
                <ProfilePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/users"
            element={
              <ProtectedRoute allowedRoles={["ID_ADMIN"]}>
                <AdminUsers />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/roles"
            element={
              <ProtectedRoute allowedRoles={["ID_ADMIN"]}>
                <AdminRoles />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/audit"
            element={
              <ProtectedRoute allowedRoles={["ID_ADMIN"]}>
                <AdminAudit />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/health"
            element={
              <ProtectedRoute allowedRoles={["ID_ADMIN"]}>
                <AdminHealth />
              </ProtectedRoute>
            }
          />

          {/* Global /profile route */}
          <Route
            path="/profile"
            element={
              <ProtectedRoute allowedRoles={["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN", "ADMIN"]}>
                <ProfilePage />
              </ProtectedRoute>
            }
          />

          {/* LMS Course Space */}
          <Route path="/courses/:allocationId" element={<CourseSpacePage />} />
        </Route>

        {/* 404 Catch-All -> Redirect to Home */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AuthProvider>
    </LanguageProvider>
  );
}
