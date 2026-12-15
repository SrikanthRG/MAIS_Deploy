import sqlite3

conn = sqlite3.connect('/app/data/mais.sqlite')
c = conn.cursor()

print("=== 1. PROGRAMS & COURSES ===")
c.execute("""
    SELECT p.code, p.name, 
           COUNT(c.id) as total_courses,
           SUM(CASE WHEN c.course_type = 'CORE' THEN 1 ELSE 0 END) as core_courses,
           SUM(CASE WHEN c.course_type = 'ELECTIVE' THEN 1 ELSE 0 END) as elective_courses
    FROM programs p
    LEFT JOIN courses c ON c.program_id = p.id
    GROUP BY p.id
""")
for row in c.fetchall():
    print(f"Program {row[0]}: total={row[2]}, core={row[3]}, elective={row[4]}")

c.execute("SELECT COUNT(*) FROM programs p LEFT JOIN courses c ON c.program_id = p.id WHERE c.id IS NULL")
print(f"Programs with 0 courses: {c.fetchone()[0]}")

print("\n=== 2. ROOM NUMBERS CHECK ===")
c.execute("SELECT COUNT(*) FROM courses WHERE default_room_id IS NULL OR default_room_number IS NULL OR default_room_number = ''")
print(f"Courses with null/empty default room: {c.fetchone()[0]}")

c.execute("SELECT COUNT(*) FROM course_allocations WHERE room_id IS NULL OR room IS NULL OR room = ''")
print(f"Allocations with null/empty room: {c.fetchone()[0]}")

c.execute("SELECT COUNT(*) FROM timetable_slots WHERE room_id IS NULL OR room IS NULL OR room = ''")
print(f"Timetable slots with null/empty room: {c.fetchone()[0]}")

print("\n=== 3. STUDENT ENROLLMENTS (3 CORE + 2 SELECTABLE = 5) ===")
c.execute("""
    SELECT 
        COUNT(DISTINCT sub.student_id) as total_students,
        MIN(sub.total_c) as min_courses,
        MAX(sub.total_c) as max_courses,
        MIN(sub.core_c) as min_core,
        MAX(sub.core_c) as max_core,
        MIN(sub.sel_c) as min_sel,
        MAX(sub.sel_c) as max_sel
    FROM (
        SELECT e.student_id,
               COUNT(ca.course_id) as total_c,
               SUM(CASE WHEN c.is_compulsory = 1 THEN 1 ELSE 0 END) as core_c,
               SUM(CASE WHEN c.is_compulsory = 0 THEN 1 ELSE 0 END) as sel_c
        FROM enrollments e
        JOIN course_allocations ca ON e.allocation_id = ca.id
        JOIN courses c ON ca.course_id = c.id
        WHERE e.status = 'ENROLLED'
        GROUP BY e.student_id
    ) sub
""")
res = c.fetchone()
print(f"Total students: {res[0]}")
print(f"Min courses: {res[1]}, Max courses: {res[2]}")
print(f"Min core courses: {res[3]}, Max core courses: {res[4]}")
print(f"Min selectable courses: {res[5]}, Max selectable courses: {res[6]}")

c.execute("""
    SELECT COUNT(*) FROM (
        SELECT e.student_id
        FROM enrollments e
        JOIN course_allocations ca ON e.allocation_id = ca.id
        JOIN courses c ON ca.course_id = c.id
        WHERE e.status = 'ENROLLED'
        GROUP BY e.student_id
        HAVING SUM(CASE WHEN c.is_compulsory = 1 THEN 1 ELSE 0 END) != 3 OR COUNT(ca.course_id) != 5
    )
""")
print(f"Students NOT having exactly 3 core and 5 total courses: {c.fetchone()[0]}")

print("\n=== 4. STUDENT TIMETABLE OVERLAPS ===")
c.execute("""
    SELECT COUNT(*)
    FROM enrollments e1
    JOIN timetable_slots ts1 ON e1.allocation_id = ts1.allocation_id
    JOIN enrollments e2 ON e1.student_id = e2.student_id AND e1.allocation_id < e2.allocation_id
    JOIN timetable_slots ts2 ON e2.allocation_id = ts2.allocation_id
    WHERE e1.status = 'ENROLLED' AND e2.status = 'ENROLLED'
      AND ts1.day_of_week = ts2.day_of_week
      AND ts1.start_time < ts2.end_time AND ts1.end_time > ts2.start_time
""")
print(f"Total student timetable overlaps across campus: {c.fetchone()[0]}")

conn.close()
