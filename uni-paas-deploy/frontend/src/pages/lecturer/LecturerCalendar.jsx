/**
 * frontend/src/pages/lecturer/LecturerCalendar.jsx
 * Personalized Lecturer Teaching & Exam Calendar (/lecturer/calendar).
 * Strictly scoped via GET /api/academics/lecturer/calendar to the signed-in lecturer's allocated courses.
 */
import React from "react";
import SchoolCalendar from "../shared/SchoolCalendar";

export default function LecturerCalendar() {
  return <SchoolCalendar mode="lecturer" />;
}
