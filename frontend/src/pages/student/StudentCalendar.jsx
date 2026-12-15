/**
 * frontend/src/pages/student/StudentCalendar.jsx
 * Personalized Student Weekly Timetable & Exam Calendar (/student/calendar).
 * Strictly scoped via GET /api/academics/student/calendar to the signed-in student's ENROLLED courses.
 */
import React from "react";
import SchoolCalendar from "../shared/SchoolCalendar";

export default function StudentCalendar() {
  return <SchoolCalendar mode="student" />;
}
