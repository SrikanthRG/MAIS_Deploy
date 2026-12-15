-- =============================================================================
-- MAIS Step 2: Complete Relational DDL Schema
-- Modular Academic Information System (Technical University of Košice - tuke.sk model)
-- Storage Engine: SQLite 3 with WAL Mode and Referential Integrity
-- =============================================================================

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- =============================================================================
-- MODULE 1: IDENTITY & ACCESS MANAGEMENT (iam)
-- =============================================================================

-- 1. Roles
CREATE TABLE IF NOT EXISTS roles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE CHECK(name IN ('STUDENT', 'LECTURER', 'ACADEMIC_OFFICE', 'ID_ADMIN')),
    description TEXT
);

-- 2. Users
CREATE TABLE IF NOT EXISTS users (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    institutional_id      TEXT NOT NULL UNIQUE,
    email                 TEXT NOT NULL UNIQUE,
    full_name             TEXT NOT NULL,
    password_hash         TEXT NOT NULL,
    role_id               INTEGER NOT NULL REFERENCES roles(id),
    is_active             INTEGER NOT NULL DEFAULT 1,
    mfa_enabled           INTEGER NOT NULL DEFAULT 0,
    mfa_secret_enc        TEXT,
    phone_enc             TEXT,
    failed_login_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until          DATETIME,
    created_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 3. User Scopes (Attribute-Based Access Control)
CREATE TABLE IF NOT EXISTS user_scopes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scope_type  TEXT NOT NULL CHECK(scope_type IN ('DEPARTMENT', 'SCHOOL', 'COURSE', 'PROGRAM', 'TEMP_SUBPERMISSION')),
    scope_value TEXT NOT NULL,
    granted_by  INTEGER NOT NULL REFERENCES users(id),
    reason      TEXT NOT NULL,
    expires_at  DATETIME,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 4. User Sessions
CREATE TABLE IF NOT EXISTS user_sessions (
    session_id       TEXT PRIMARY KEY,
    user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role_name        TEXT NOT NULL,
    ip_address       TEXT,
    user_agent       TEXT,
    created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_activity_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at       DATETIME NOT NULL,
    is_revoked       INTEGER NOT NULL DEFAULT 0,
    revoked_by       INTEGER REFERENCES users(id),
    revoked_at       DATETIME
);

-- 5. Audit Logs (Tamper-Evident Append-Only)
CREATE TABLE IF NOT EXISTS audit_logs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actor_user_id    INTEGER REFERENCES users(id),
    actor_role       TEXT,
    action_type      TEXT NOT NULL,
    target_entity    TEXT NOT NULL,
    target_entity_id TEXT,
    source_ip        TEXT,
    before_state     TEXT,
    after_state      TEXT,
    reason           TEXT,
    prev_hash        TEXT,
    entry_hash       TEXT NOT NULL
);

-- Triggers for Audit Immutability
CREATE TRIGGER IF NOT EXISTS prevent_audit_update
BEFORE UPDATE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'Audit logs are immutable and cannot be modified');
END;

CREATE TRIGGER IF NOT EXISTS prevent_audit_delete
BEFORE DELETE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'Audit logs are immutable and cannot be deleted');
END;

-- 6. System Settings
CREATE TABLE IF NOT EXISTS system_settings (
    key        TEXT PRIMARY KEY,
    value_enc  TEXT NOT NULL,
    is_secret  INTEGER NOT NULL DEFAULT 0,
    updated_by INTEGER REFERENCES users(id),
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 6b. Comprehensive Academic & Civil Demographics User Profiles
CREATE TABLE IF NOT EXISTS user_profiles (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    chip_card_number       TEXT,
    student_number         TEXT,
    study_number           TEXT,
    birth_date             TEXT,
    place_of_birth         TEXT,
    personal_id_number     TEXT,
    id_card_number         TEXT,
    passport_number        TEXT,
    citizenship            TEXT,
    marital_status         TEXT,
    health_status          TEXT,
    permanent_address      TEXT,
    correspondence_address TEXT,
    phone                  TEXT,
    email                  TEXT,
    created_at             DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at             DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- =============================================================================
-- MODULE 2: ACADEMICS (academics)
-- =============================================================================

-- 7. Schools
CREATE TABLE IF NOT EXISTS schools (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    is_archived INTEGER NOT NULL DEFAULT 0
);

-- 8. Departments
CREATE TABLE IF NOT EXISTS departments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    school_id   INTEGER NOT NULL REFERENCES schools(id),
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    is_archived INTEGER NOT NULL DEFAULT 0
);

-- 9. Programs
CREATE TABLE IF NOT EXISTS programs (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id          INTEGER NOT NULL REFERENCES departments(id),
    code                   TEXT NOT NULL UNIQUE,
    name                   TEXT NOT NULL,
    level                  TEXT NOT NULL CHECK(level IN ('UG', 'PG')),
    duration_semesters     INTEGER NOT NULL,
    total_credits_required INTEGER NOT NULL,
    grading_regulation     TEXT,
    is_archived            INTEGER NOT NULL DEFAULT 0
);

-- 10. Semesters
CREATE TABLE IF NOT EXISTS semesters (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    code                 TEXT NOT NULL UNIQUE,
    start_date           DATE NOT NULL,
    end_date             DATE NOT NULL,
    is_active            INTEGER NOT NULL DEFAULT 0,
    registration_locked  INTEGER NOT NULL DEFAULT 0,
    elective_window_open INTEGER NOT NULL DEFAULT 0,
    elective_window_start DATETIME,
    elective_window_end   DATETIME
);

-- 11. Student Profiles
CREATE TABLE IF NOT EXISTS student_profiles (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    roll_number         TEXT NOT NULL UNIQUE,
    program_id          INTEGER NOT NULL REFERENCES programs(id),
    department_id       INTEGER NOT NULL REFERENCES departments(id),
    batch_year          INTEGER NOT NULL,
    current_semester    INTEGER NOT NULL,
    advisor_lecturer_id INTEGER REFERENCES users(id),
    academic_status     TEXT NOT NULL DEFAULT 'ACTIVE' CHECK(academic_status IN ('ACTIVE', 'PROMOTED', 'GRADUATED', 'SUSPENDED')),
    dob_enc             TEXT,
    address_enc         TEXT,
    study_group         TEXT DEFAULT '1-INF-A'
);

-- 12. Lecturer Profiles
CREATE TABLE IF NOT EXISTS lecturer_profiles (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    staff_code    TEXT NOT NULL UNIQUE,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    designation   TEXT NOT NULL,
    office_room   TEXT
);

-- 13. Courses
CREATE TABLE IF NOT EXISTS courses (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id          INTEGER NOT NULL REFERENCES departments(id),
    program_id             INTEGER REFERENCES programs(id),
    code                   TEXT NOT NULL UNIQUE,
    title                  TEXT NOT NULL,
    credits                INTEGER NOT NULL,
    course_type            TEXT NOT NULL CHECK(course_type IN ('CORE', 'ELECTIVE', 'OPEN_ELECTIVE', 'PRACTICAL')),
    capacity               INTEGER NOT NULL,
    prerequisite_course_id INTEGER REFERENCES courses(id),
    syllabus_url           TEXT,
    abbreviation           TEXT,
    academic_year          TEXT DEFAULT '2026/2027',
    term                   TEXT DEFAULT 'WT' CHECK(term IN ('WT', 'ST')),
    language               TEXT DEFAULT 'SK' CHECK(language IN ('EN', 'SK', 'EN/SK')),
    is_archived            INTEGER NOT NULL DEFAULT 0,
    is_open_elective       INTEGER NOT NULL DEFAULT 0,
    is_compulsory          INTEGER NOT NULL DEFAULT 0,
    default_room_id        INTEGER REFERENCES rooms(id),
    default_room_number    TEXT
);

-- 14. Course Allocations
CREATE TABLE IF NOT EXISTS course_allocations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id   INTEGER NOT NULL REFERENCES courses(id),
    semester_id INTEGER NOT NULL REFERENCES semesters(id),
    lecturer_id INTEGER NOT NULL REFERENCES users(id),
    section     TEXT NOT NULL DEFAULT 'A',
    room_id     INTEGER REFERENCES rooms(id),
    room        TEXT,
    UNIQUE(course_id, semester_id, section)
);

-- 15. Enrollments
CREATE TABLE IF NOT EXISTS enrollments (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id       INTEGER NOT NULL REFERENCES student_profiles(id),
    allocation_id    INTEGER NOT NULL REFERENCES course_allocations(id),
    status           TEXT NOT NULL DEFAULT 'ENROLLED' CHECK(status IN ('ENROLLED', 'DROPPED', 'COMPLETED', 'REJECTED')),
    rejection_reason TEXT,
    enrolled_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(student_id, allocation_id)
);

-- 16. Timetable Slots
CREATE TABLE IF NOT EXISTS timetable_slots (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    room          TEXT NOT NULL,
    day_of_week   TEXT NOT NULL CHECK(day_of_week IN ('MON','TUE','WED','THU','FRI','SAT')),
    start_time    TEXT NOT NULL,
    end_time      TEXT NOT NULL,
    slot_type     TEXT NOT NULL CHECK(slot_type IN ('LECTURE', 'LAB', 'TUTORIAL', 'SEMINAR')),
    room_id       INTEGER REFERENCES rooms(id),
    session_date  DATE
);

-- 17. Attendance Records
CREATE TABLE IF NOT EXISTS attendance_records (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id INTEGER NOT NULL REFERENCES course_allocations(id),
    student_id    INTEGER NOT NULL REFERENCES student_profiles(id),
    session_date  DATE NOT NULL,
    hour_slot     INTEGER NOT NULL,
    status        TEXT NOT NULL CHECK(status IN ('PRESENT', 'ABSENT', 'EXCUSED')),
    marked_by     INTEGER NOT NULL REFERENCES users(id),
    marked_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_locked     INTEGER NOT NULL DEFAULT 0,
    unlocked_by   INTEGER REFERENCES users(id),
    unlock_reason TEXT,
    UNIQUE(allocation_id, student_id, session_date, hour_slot)
);

-- 18. Notices
CREATE TABLE IF NOT EXISTS notices (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id INTEGER REFERENCES departments(id),
    author_id     INTEGER NOT NULL REFERENCES users(id),
    title         TEXT NOT NULL,
    body          TEXT NOT NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- =============================================================================
-- MODULE 3: EXAMINATIONS (exams)
-- =============================================================================

-- 19. Exam Schedules
CREATE TABLE IF NOT EXISTS exam_schedules (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id INTEGER NOT NULL REFERENCES course_allocations(id),
    exam_date     DATE NOT NULL,
    start_time    TEXT NOT NULL,
    end_time      TEXT NOT NULL,
    room          TEXT NOT NULL,
    room_id       INTEGER REFERENCES rooms(id),
    exam_type     TEXT NOT NULL CHECK(exam_type IN ('INTERNAL', 'END_SEMESTER', 'PRACTICAL'))
);

-- 20. Assessment Components
CREATE TABLE IF NOT EXISTS assessment_components (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id  INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    title          TEXT NOT NULL,
    component_type TEXT NOT NULL CHECK(component_type IN ('INTERNAL', 'EXTERNAL', 'PRACTICAL')),
    weight_percent REAL NOT NULL CHECK(weight_percent > 0 AND weight_percent <= 100),
    max_score      REAL NOT NULL CHECK(max_score > 0)
);

-- 21. Student Marks
CREATE TABLE IF NOT EXISTS student_marks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    component_id    INTEGER NOT NULL REFERENCES assessment_components(id) ON DELETE CASCADE,
    student_id      INTEGER NOT NULL REFERENCES student_profiles(id),
    raw_score       REAL NOT NULL,
    moderated_score REAL,
    state           TEXT NOT NULL DEFAULT 'DRAFT' CHECK(state IN ('DRAFT', 'LOCKED', 'MODERATED', 'PUBLISHED')),
    entered_by      INTEGER NOT NULL REFERENCES users(id),
    locked_at       DATETIME,
    moderated_by    INTEGER REFERENCES users(id),
    UNIQUE(component_id, student_id)
);

-- 22. Semester Results
CREATE TABLE IF NOT EXISTS semester_results (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id           INTEGER NOT NULL REFERENCES student_profiles(id),
    semester_id          INTEGER NOT NULL REFERENCES semesters(id),
    sgpa                 REAL NOT NULL,
    cgpa                 REAL NOT NULL,
    total_credits_earned INTEGER NOT NULL,
    result_status        TEXT NOT NULL CHECK(result_status IN ('PASS', 'ARREAR', 'WITHHELD')),
    is_published         INTEGER NOT NULL DEFAULT 0,
    published_by         INTEGER REFERENCES users(id),
    published_at         DATETIME,
    UNIQUE(student_id, semester_id)
);

-- 23. Verification Requests (External Third-Party Direct Verification)
CREATE TABLE IF NOT EXISTS verification_requests (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    verification_code TEXT NOT NULL UNIQUE,
    student_id        INTEGER NOT NULL REFERENCES student_profiles(id),
    requester_org     TEXT NOT NULL,
    requester_email   TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING', 'VERIFIED', 'REJECTED')),
    verified_by       INTEGER REFERENCES users(id),
    remarks           TEXT,
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    verified_at       DATETIME
);

-- =============================================================================
-- MODULE 4: FINANCE & REQUESTS (finance)
-- =============================================================================

-- 24. Fee Ledgers
CREATE TABLE IF NOT EXISTS fee_ledgers (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id   INTEGER NOT NULL REFERENCES student_profiles(id),
    semester_id  INTEGER NOT NULL REFERENCES semesters(id),
    fee_category TEXT NOT NULL CHECK(fee_category IN ('TUITION', 'EXAM', 'LAB', 'LIBRARY')),
    amount_due   REAL NOT NULL,
    amount_paid  REAL NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'UNPAID' CHECK(status IN ('UNPAID', 'PARTIAL', 'PAID', 'WAIVED')),
    due_date     DATE NOT NULL
);

-- 25. Payment Receipts
CREATE TABLE IF NOT EXISTS payment_receipts (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_number     TEXT NOT NULL UNIQUE,
    ledger_id          INTEGER NOT NULL REFERENCES fee_ledgers(id),
    student_id         INTEGER NOT NULL REFERENCES student_profiles(id),
    amount             REAL NOT NULL,
    payment_method     TEXT NOT NULL CHECK(payment_method IN ('UPI', 'CARD', 'NETBANKING')),
    transaction_ref_enc TEXT NOT NULL,
    paid_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 26. Student Requests (Bonafide, Revaluation, Duplicate ID, Leave)
CREATE TABLE IF NOT EXISTS student_requests (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id     INTEGER NOT NULL REFERENCES student_profiles(id),
    request_type   TEXT NOT NULL CHECK(request_type IN ('BONAFIDE', 'REVALUATION', 'DUPLICATE_ID', 'LEAVE')),
    target_role    TEXT NOT NULL CHECK(target_role IN ('LECTURER', 'ACADEMIC_OFFICE', 'FINANCE')),
    details        TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'SUBMITTED' CHECK(status IN ('SUBMITTED', 'APPROVED', 'REJECTED', 'COMPLETED')),
    reviewed_by    INTEGER REFERENCES users(id),
    reviewer_notes TEXT,
    created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for Query Performance & FK lookups
CREATE INDEX IF NOT EXISTS idx_users_role_id ON users(role_id);
CREATE INDEX IF NOT EXISTS idx_users_institutional_id ON users(institutional_id);
CREATE INDEX IF NOT EXISTS idx_user_scopes_user_id ON user_scopes(user_id);
CREATE INDEX IF NOT EXISTS idx_user_sessions_user_id ON user_sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_actor ON audit_logs(actor_user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_target ON audit_logs(target_entity, target_entity_id);
CREATE INDEX IF NOT EXISTS idx_students_user_id ON student_profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_students_dept ON student_profiles(department_id);
CREATE INDEX IF NOT EXISTS idx_students_program ON student_profiles(program_id);
CREATE INDEX IF NOT EXISTS idx_lecturers_user_id ON lecturer_profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_courses_dept ON courses(department_id);
CREATE INDEX IF NOT EXISTS idx_allocations_course ON course_allocations(course_id);
CREATE INDEX IF NOT EXISTS idx_allocations_semester ON course_allocations(semester_id);
CREATE INDEX IF NOT EXISTS idx_enrollments_student ON enrollments(student_id);
CREATE INDEX IF NOT EXISTS idx_attendance_alloc_student ON attendance_records(allocation_id, student_id);
CREATE INDEX IF NOT EXISTS idx_marks_student ON student_marks(student_id);
CREATE INDEX IF NOT EXISTS idx_marks_component ON student_marks(component_id);
CREATE INDEX IF NOT EXISTS idx_ledgers_student ON fee_ledgers(student_id);
CREATE INDEX IF NOT EXISTS idx_requests_student ON student_requests(student_id);

-- =============================================================================
-- EXTENDED UNIVERSITY DOMAINS (TUKE MAIS EXPANSION)
-- =============================================================================

-- 27. Course Co-requisites
CREATE TABLE IF NOT EXISTS course_corequisites (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id             INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    corequisite_course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    created_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(course_id, corequisite_course_id)
);

-- 28. Curriculum Versions
CREATE TABLE IF NOT EXISTS curriculum_versions (
    id                         INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id                 INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    academic_year              TEXT NOT NULL,
    category                   TEXT NOT NULL CHECK(category IN ('CORE', 'ELECTIVE', 'THESIS')),
    min_credits                INTEGER NOT NULL DEFAULT 0,
    required_course_codes_json TEXT NOT NULL DEFAULT '[]',
    created_at                 DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(program_id, academic_year, category)
);

-- 29. Rooms & Facilities
CREATE TABLE IF NOT EXISTS rooms (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    building             TEXT NOT NULL,
    room_code            TEXT NOT NULL UNIQUE,
    room_number          TEXT UNIQUE,
    abbreviation         TEXT,
    name                 TEXT,
    room_type            TEXT NOT NULL DEFAULT 'LECTURE_HALL' CHECK(room_type IN ('AUDITORIUM', 'LECTURE_HALL', 'COMPUTER_LAB', 'HARDWARE_LAB', 'SEMINAR_ROOM', 'CONFERENCE_ROOM', 'STUDY_STUDIO')),
    capacity             INTEGER NOT NULL DEFAULT 30,
    seating_capacity     INTEGER NOT NULL DEFAULT 30,
    faculty_id           INTEGER REFERENCES schools(id),
    department_id        INTEGER REFERENCES departments(id),
    equipment_specs_json TEXT DEFAULT '{}',
    equipment_json       TEXT DEFAULT '[]',
    facilities_json      TEXT DEFAULT '[]',
    is_active            INTEGER NOT NULL DEFAULT 1,
    created_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 30. Waitlist Entries
CREATE TABLE IF NOT EXISTS waitlist_entries (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    student_id    INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    position      INTEGER NOT NULL,
    status        TEXT NOT NULL DEFAULT 'WAITING' CHECK(status IN ('WAITING', 'PROMOTED', 'DROPPED')),
    requested_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    promoted_at   DATETIME,
    UNIQUE(allocation_id, student_id)
);

-- 31. Course Subgroups (Labs / Seminars)
CREATE TABLE IF NOT EXISTS course_subgroups (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    subgroup_type TEXT NOT NULL CHECK(subgroup_type IN ('LAB', 'SEMINAR', 'PROJECT')),
    capacity      INTEGER NOT NULL DEFAULT 25,
    room_id       INTEGER REFERENCES rooms(id),
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 32. Teaching Assistant Delegations
CREATE TABLE IF NOT EXISTS ta_delegations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id    INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    ta_user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    permissions_json TEXT NOT NULL DEFAULT '["MARK_ATTENDANCE","GRADE_LABS"]',
    granted_by       INTEGER NOT NULL REFERENCES users(id),
    created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 33. Learning Materials
CREATE TABLE IF NOT EXISTS learning_materials (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    week_number   INTEGER NOT NULL DEFAULT 1,
    topic         TEXT NOT NULL,
    title         TEXT NOT NULL,
    file_url      TEXT NOT NULL,
    version       INTEGER NOT NULL DEFAULT 1,
    release_at    DATETIME,
    material_type TEXT NOT NULL DEFAULT 'SLIDES' CHECK(material_type IN ('SLIDES', 'LAB_SHEET', 'EXTERNAL_LINK', 'RECORDED_LECTURE', 'DOCUMENT')),
    is_hidden     INTEGER NOT NULL DEFAULT 0,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 34. Attendance QR Tokens
CREATE TABLE IF NOT EXISTS attendance_qr_tokens (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    token_hash    TEXT NOT NULL UNIQUE,
    expires_at    DATETIME NOT NULL,
    created_by    INTEGER NOT NULL REFERENCES users(id),
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 35. Academic Calendar Events
CREATE TABLE IF NOT EXISTS academic_calendar_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    semester_id INTEGER NOT NULL REFERENCES semesters(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    event_type  TEXT NOT NULL CHECK(event_type IN ('REGISTRATION', 'ADD_DROP', 'EXAM_PERIOD', 'GRADE_DEADLINE', 'HOLIDAY', 'OTHER')),
    start_date  DATE NOT NULL,
    end_date    DATE NOT NULL,
    description TEXT,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 36. Course Assignments
CREATE TABLE IF NOT EXISTS assignments (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id      INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    title              TEXT NOT NULL,
    description        TEXT,
    max_score          REAL NOT NULL DEFAULT 100.0,
    weight_percent     REAL NOT NULL DEFAULT 10.0,
    hard_deadline      DATETIME NOT NULL,
    late_penalty_pct   REAL NOT NULL DEFAULT 10.0,
    allowed_file_types TEXT NOT NULL DEFAULT '.pdf,.zip',
    max_size_mb        INTEGER NOT NULL DEFAULT 10,
    rubric_json        TEXT DEFAULT '{}',
    created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 37. Assignment Submissions
CREATE TABLE IF NOT EXISTS assignment_submissions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    assignment_id    INTEGER NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
    student_id       INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    file_path        TEXT NOT NULL,
    submitted_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    similarity_score REAL DEFAULT 0.0,
    grade            REAL,
    feedback         TEXT,
    is_late          INTEGER NOT NULL DEFAULT 0,
    graded_by        INTEGER REFERENCES users(id),
    UNIQUE(assignment_id, student_id)
);

-- 38. Online Quizzes
CREATE TABLE IF NOT EXISTS quizzes (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id      INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    title              TEXT NOT NULL,
    time_limit_minutes INTEGER NOT NULL DEFAULT 30,
    passing_score      REAL NOT NULL DEFAULT 50.0,
    is_active          INTEGER NOT NULL DEFAULT 1,
    created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 39. Quiz Attempts
CREATE TABLE IF NOT EXISTS quiz_attempts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    quiz_id      INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
    student_id   INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    started_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at DATETIME,
    score        REAL,
    max_score    REAL NOT NULL DEFAULT 100.0,
    answers_json TEXT DEFAULT '{}'
);

-- 40. Exam Slots
CREATE TABLE IF NOT EXISTS exam_slots (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    schedule_id    INTEGER REFERENCES exam_schedules(id) ON DELETE CASCADE,
    room_id        INTEGER REFERENCES rooms(id),
    invigilator_id INTEGER REFERENCES users(id),
    exam_date      DATE NOT NULL,
    start_time     TEXT NOT NULL,
    end_time       TEXT NOT NULL,
    seat_capacity  INTEGER NOT NULL DEFAULT 50,
    is_resit       INTEGER NOT NULL DEFAULT 0,
    created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 41. Exam Registrations
CREATE TABLE IF NOT EXISTS exam_registrations (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_id       INTEGER NOT NULL REFERENCES exam_slots(id) ON DELETE CASCADE,
    student_id    INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    status        TEXT NOT NULL DEFAULT 'REGISTERED' CHECK(status IN ('REGISTERED', 'CANCELLED', 'ABSENT', 'ATTENDED')),
    registered_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(slot_id, student_id)
);

-- 42. Question Bank Items
CREATE TABLE IF NOT EXISTS question_bank_items (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id      INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    question_text  TEXT NOT NULL,
    question_type  TEXT NOT NULL DEFAULT 'MCQ' CHECK(question_type IN ('MCQ', 'TRUE_FALSE', 'TEXT')),
    options_json   TEXT DEFAULT '[]',
    correct_answer TEXT NOT NULL,
    points         REAL NOT NULL DEFAULT 1.0,
    created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 43. Grade Appeals
CREATE TABLE IF NOT EXISTS grade_appeals (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    mark_id            INTEGER NOT NULL REFERENCES student_marks(id) ON DELETE CASCADE,
    student_id         INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    reason             TEXT NOT NULL,
    status             TEXT NOT NULL DEFAULT 'SUBMITTED' CHECK(status IN ('SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'REJECTED')),
    appeal_window_end  DATETIME NOT NULL,
    resolution_notes   TEXT,
    resolved_by        INTEGER REFERENCES users(id),
    resolved_at        DATETIME,
    created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 44. Thesis Topics
CREATE TABLE IF NOT EXISTS thesis_topics (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id INTEGER NOT NULL REFERENCES departments(id) ON DELETE CASCADE,
    supervisor_id INTEGER NOT NULL REFERENCES users(id),
    title         TEXT NOT NULL,
    description   TEXT,
    max_students  INTEGER NOT NULL DEFAULT 1,
    status        TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN', 'ASSIGNED', 'COMPLETED')),
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 45. Thesis Proposals
CREATE TABLE IF NOT EXISTS thesis_proposals (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id      INTEGER NOT NULL REFERENCES thesis_topics(id) ON DELETE CASCADE,
    student_id    INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    supervisor_id INTEGER NOT NULL REFERENCES users(id),
    proposal_text TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'SUBMITTED' CHECK(status IN ('SUBMITTED', 'APPROVED', 'REJECTED')),
    submitted_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    approved_at   DATETIME,
    UNIQUE(student_id)
);

-- 46. Thesis Milestones
CREATE TABLE IF NOT EXISTS thesis_milestones (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    proposal_id    INTEGER NOT NULL REFERENCES thesis_proposals(id) ON DELETE CASCADE,
    milestone_name TEXT NOT NULL,
    draft_url      TEXT,
    review_notes   TEXT,
    status         TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING', 'SUBMITTED', 'ACCEPTED', 'REVISE')),
    submitted_at   DATETIME,
    reviewed_at    DATETIME
);

-- 47. Thesis Defenses
CREATE TABLE IF NOT EXISTS thesis_defenses (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    proposal_id    INTEGER NOT NULL REFERENCES thesis_proposals(id) ON DELETE CASCADE,
    defense_date   DATETIME NOT NULL,
    committee_json TEXT NOT NULL DEFAULT '[]',
    defense_score  REAL,
    passed         INTEGER,
    remarks        TEXT,
    created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 48. Scholarships & Grants
CREATE TABLE IF NOT EXISTS scholarships (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id   INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    amount       REAL NOT NULL,
    semester_id  INTEGER NOT NULL REFERENCES semesters(id),
    status       TEXT NOT NULL DEFAULT 'AWARDED' CHECK(status IN ('AWARDED', 'DISBURSED', 'CANCELLED')),
    awarded_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    disbursed_at DATETIME
);

-- 49. Student Administrative Holds
CREATE TABLE IF NOT EXISTS student_holds (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    hold_type   TEXT NOT NULL CHECK(hold_type IN ('FINANCIAL', 'LIBRARY', 'DORMITORY', 'ACADEMIC')),
    reason      TEXT NOT NULL,
    placed_by   INTEGER NOT NULL REFERENCES users(id),
    placed_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at DATETIME,
    is_active   INTEGER NOT NULL DEFAULT 1
);

-- 50. Office Hour Consultation Slots
CREATE TABLE IF NOT EXISTS office_hour_slots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    lecturer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day_of_week TEXT NOT NULL CHECK(day_of_week IN ('MON', 'TUE', 'WED', 'THU', 'FRI')),
    start_time  TEXT NOT NULL,
    end_time    TEXT NOT NULL,
    location    TEXT NOT NULL,
    capacity    INTEGER NOT NULL DEFAULT 5,
    is_active   INTEGER NOT NULL DEFAULT 1,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 51. Office Hour Bookings
CREATE TABLE IF NOT EXISTS office_hour_bookings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_id      INTEGER NOT NULL REFERENCES office_hour_slots(id) ON DELETE CASCADE,
    student_id   INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    booking_date DATE NOT NULL,
    topic        TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'CONFIRMED' CHECK(status IN ('CONFIRMED', 'CANCELLED', 'COMPLETED')),
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 52. Direct & Broadcast Messages
CREATE TABLE IF NOT EXISTS messages (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id            INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipient_id         INTEGER REFERENCES users(id) ON DELETE CASCADE,
    course_allocation_id INTEGER REFERENCES course_allocations(id) ON DELETE CASCADE,
    subject              TEXT NOT NULL,
    body                 TEXT NOT NULL,
    is_broadcast         INTEGER NOT NULL DEFAULT 0,
    created_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at              DATETIME
);

-- 53. Helpdesk Support Tickets
CREATE TABLE IF NOT EXISTS helpdesk_tickets (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category         TEXT NOT NULL CHECK(category IN ('IT', 'ACADEMIC', 'FINANCE', 'FACILITIES', 'OTHER')),
    subject          TEXT NOT NULL,
    message          TEXT NOT NULL,
    priority         TEXT NOT NULL DEFAULT 'MEDIUM' CHECK(priority IN ('LOW', 'MEDIUM', 'HIGH', 'URGENT')),
    status           TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED')),
    assigned_to      INTEGER REFERENCES users(id),
    resolution_notes TEXT,
    created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 54. Anonymized Course Evaluations
CREATE TABLE IF NOT EXISTS course_evaluations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id    INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    semester_id      INTEGER NOT NULL REFERENCES semesters(id),
    rating_teaching  INTEGER NOT NULL CHECK(rating_teaching BETWEEN 1 AND 5),
    rating_materials INTEGER NOT NULL CHECK(rating_materials BETWEEN 1 AND 5),
    rating_clarity   INTEGER NOT NULL CHECK(rating_clarity BETWEEN 1 AND 5),
    comments         TEXT,
    submitted_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 55. Evaluation Completions (Student tracking without linking responses)
CREATE TABLE IF NOT EXISTS evaluation_completions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id INTEGER NOT NULL REFERENCES course_allocations(id) ON DELETE CASCADE,
    student_id    INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    completed_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(allocation_id, student_id)
);

-- 56. Real-time Notifications
CREATE TABLE IF NOT EXISTS notifications (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title             TEXT NOT NULL,
    message           TEXT NOT NULL,
    notification_type TEXT NOT NULL DEFAULT 'SYSTEM' CHECK(notification_type IN ('ACADEMIC', 'EXAM', 'FINANCE', 'SYSTEM', 'MESSAGE')),
    action_link       TEXT,
    is_read           INTEGER NOT NULL DEFAULT 0,
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 57. IAM Support Impersonation Sessions
CREATE TABLE IF NOT EXISTS impersonation_sessions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reason         TEXT NOT NULL,
    started_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended_at       DATETIME,
    is_active      INTEGER NOT NULL DEFAULT 1
);

-- 56. Student Material Completions (LMS Progress Tracking)
CREATE TABLE IF NOT EXISTS student_material_completions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id   INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    material_id  INTEGER NOT NULL REFERENCES learning_materials(id) ON DELETE CASCADE,
    completed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(student_id, material_id)
);
