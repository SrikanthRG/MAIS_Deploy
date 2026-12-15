import React, { createContext, useContext, useState, useEffect } from "react";

const translations = {
  en: {
    // Topbar & System
    university_name: "Technical University of Košice",
    faculty_name: "Faculty of Electrical Engineering and Informatics",
    language: "Language",
    notifications: "Notifications",
    no_notifications: "No notifications",
    mark_all_read: "Mark all as read",
    logout: "Sign Out",
    search_placeholder: "Search courses, rooms, notices...",
    impersonating_banner: "Impersonation Active: Viewing system as",
    exit_impersonation: "Exit Impersonation",
    nav_profile: "My Profile",
    
    // Navigation - Student
    nav_dashboard: "Dashboard",
    nav_academics: "Academics",
    nav_exams: "Examinations",
    nav_fees: "Fees & Requests",
    
    // Navigation - Lecturer
    nav_courses: "My Courses",
    nav_attendance: "Attendance",
    nav_assessments: "Assessments",
    nav_advising: "Student Advising",
    
    // Navigation - Academic Office
    nav_programs: "Programs & Structure",
    nav_enrollment: "Enrollment & Timetables",
    nav_exam_control: "Exam Control & Results",
    nav_verification: "Direct Verification",
    
    // Navigation - ID Admin
    nav_users: "User Directory",
    nav_roles: "Role & ABAC Scopes",
    nav_audit: "Sessions & Audit",
    nav_health: "System Health",

    // Common
    save: "Save",
    submit: "Submit",
    cancel: "Cancel",
    close: "Close",
    download: "Download",
    loading: "Loading...",
    error: "Error",
    success: "Success",
    status: "Status",
    actions: "Actions",
    details: "Details",
    active: "Active",
    resolved: "Resolved"
  },
  sk: {
    // Topbar & System
    university_name: "Technická univerzita v Košiciach",
    faculty_name: "Fakulta elektrotechniky a informatiky",
    language: "Jazyk",
    notifications: "Upozornenia",
    no_notifications: "Žiadne nové upozornenia",
    mark_all_read: "Označiť všetko ako prečítané",
    logout: "Odhlásiť sa",
    search_placeholder: "Hľadať predmety, miestnosti, oznamy...",
    impersonating_banner: "Aktívne vystupovanie: Prezeráte systém ako",
    exit_impersonation: "Ukončiť vystupovanie",
    nav_profile: "Môj profil",
    
    // Navigation - Student
    nav_dashboard: "Nástenka",
    nav_academics: "Štúdium",
    nav_exams: "Skúšky a hodnotenie",
    nav_fees: "Poplatky a žiadosti",
    
    // Navigation - Lecturer
    nav_courses: "Moje predmety",
    nav_attendance: "Dochádzka",
    nav_assessments: "Priebežné hodnotenie",
    nav_advising: "Vedenie študentov",
    
    // Navigation - Academic Office
    nav_programs: "Programy a štruktúra",
    nav_enrollment: "Zápis a rozvrhy",
    nav_exam_control: "Správa skúšok a výsledkov",
    nav_verification: "Overovanie diplomov",
    
    // Navigation - ID Admin
    nav_users: "Správa používateľov",
    nav_roles: "Roly a oprávnenia",
    nav_audit: "Relácie a auditný záznam",
    nav_health: "Stav systému",

    // Common
    save: "Uložiť",
    submit: "Odoslať",
    cancel: "Zrušiť",
    close: "Zavrieť",
    download: "Stiahnuť",
    loading: "Načítava sa...",
    error: "Chyba",
    success: "Úspech",
    status: "Stav",
    actions: "Akcie",
    details: "Podrobnosti",
    active: "Aktívne",
    resolved: "Vyriešené"
  }
};

const LanguageContext = createContext();

export function LanguageProvider({ children }) {
  const [lang, setLang] = useState(() => {
    return localStorage.getItem("mais_lang") || "sk";
  });

  useEffect(() => {
    localStorage.setItem("mais_lang", lang);
  }, [lang]);

  const toggleLanguage = () => {
    setLang((prev) => (prev === "sk" ? "en" : "sk"));
  };

  const t = (key, fallback = "") => {
    const dict = translations[lang] || translations.en;
    return dict[key] || fallback || key;
  };

  return (
    <LanguageContext.Provider value={{ lang, setLang, toggleLanguage, t }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  if (!context) {
    throw new Error("useLanguage must be used within a LanguageProvider");
  }
  return context;
}
