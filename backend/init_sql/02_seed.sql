-- =============================================================================
-- MAIS Step 2: Institutional Reference Seed Data
-- Modular Academic Information System (Technical University of Košice - tuke.sk)
-- Note: Sensitive fields (Bcrypt hashes, Fernet-encrypted PII) are populated
-- dynamically and idempotently by backend/core/seeder.py on container startup.
-- =============================================================================

PRAGMA foreign_keys = ON;

-- 1. Roles
INSERT OR IGNORE INTO roles (id, name, description) VALUES
  (1, 'STUDENT', 'Student enrolled in academic programs'),
  (2, 'LECTURER', 'Faculty member responsible for teaching and assessments'),
  (3, 'ACADEMIC_OFFICE', 'Controller of Examinations and Academic Registrar'),
  (4, 'ID_ADMIN', 'Identity Administrator and System Superuser');

-- 2. Schools / Faculties
INSERT OR IGNORE INTO schools (id, code, name, is_archived) VALUES
  (1, 'FEI', 'Faculty of Electrical Engineering and Informatics (FEI)', 0),
  (2, 'EkF', 'Faculty of Economics (EkF)', 0);

-- 3. Departments
INSERT OR IGNORE INTO departments (id, school_id, code, name, is_archived) VALUES
  (1, 1, 'KPI', 'Department of Computers and Informatics (KPI)', 0),
  (2, 2, 'KF', 'Department of Finance (KF)', 0);

-- 4. Programs
INSERT OR IGNORE INTO programs (id, department_id, code, name, level, duration_semesters, total_credits_required, grading_regulation, is_archived) VALUES
  (1, 1, 'BC-INF', 'B.Sc. Informatics (BC-INF)', 'UG', 4, 200, '{"regulation": "2023", "pass_mark": 50, "attendance_min": 75}', 0),
  (2, 1, 'ING-IS', 'M.Sc. Intelligent Systems (ING-IS)', 'PG', 4, 200, '{"regulation": "2023", "pass_mark": 50, "attendance_min": 75}', 0);

-- 5. Semesters
INSERT OR IGNORE INTO semesters (id, code, start_date, end_date, is_active, registration_locked, elective_window_open, elective_window_start, elective_window_end) VALUES
  (1, '2026-WT', '2026-09-15', '2027-01-31', 1, 1, 0, '2026-06-15 09:00:00', '2026-07-15 23:59:59');
