"""
backend/core/seeder.py
Institutional Database Seeder for MAIS (tuke.sk).
Idempotently seeds baseline roles, administrative & academic users,
departmental hierarchies, 30 constant rooms, 30 lecturers, 240 students across 4 stages,
100 courses (33 core, 47 elective, 20 open electives, all 20 credits), 4 semesters (2-year degree), course allocations,
collision-free timetable grid, student attendance, ledger transactions,
and genesis tamper-evident audit log.
"""
import os
import json
import logging
import hashlib
import random
from datetime import datetime, date, timedelta

import bcrypt
from sqlalchemy import text
from core.database import db
from core.crypto import crypto_manager
from modules.iam.models import Role, User, UserScope, AuditLog, SystemSetting, UserProfile
from modules.academics.models import (
    School, Department, Program, Semester,
    StudentProfile, LecturerProfile,
    Course, CourseAllocation, Enrollment,
    TimetableSlot, AttendanceRecord, Notice,
    CourseCorequisite, CurriculumVersion, Room,
    WaitlistEntry, CourseSubgroup, TADelegation,
    LearningMaterial, AttendanceQRToken, AcademicCalendarEvent,
    StudentMaterialCompletion
)
from modules.exams.models import (
    ExamSchedule, AssessmentComponent, StudentMark, SemesterResult,
    Assignment, AssignmentSubmission, Quiz, QuizAttempt,
    ExamSlot, ExamRegistration, QuestionBankItem, GradeAppeal,
    ThesisTopic, ThesisProposal, ThesisMilestone, ThesisDefense
)
from modules.finance.models import (
    FeeLedger, PaymentReceipt, StudentRequest,
    Scholarship, StudentHold, OfficeHourSlot, OfficeHourBooking,
    Message, HelpdeskTicket, CourseEvaluation, EvaluationCompletion,
    Notification
)
from modules.iam.models import ImpersonationSession

logger = logging.getLogger("seeder")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

DEV_ADMIN_MFA_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
DEV_AO_MFA_SECRET    = "KRSXG5CTMVRXEZLUKRSXG5CTMVRXEZLU"

# ── 50 Constant Rooms across TUKE Buildings ──────────────────────────────────
ROOMS_CONSTANT = [
    # ── 4 Auditoriums / Grand Halls ──
    ("AULA-MAX", "AULA-01", "MAX", "Aula Maxima", "AULA-MAIN", "AUDITORIUM", 300, ["Stage Lighting", "Concert Acoustics", "Dual 4K Projectors", "Audio System", "AC"]),
    ("AULA-A1", "AULA-02", "A1", "Main Auditorium A1", "AULA-MAIN", "AUDITORIUM", 220, ["Laser Projector", "Smart Podium", "Wireless Mics", "AC"]),
    ("PK6-301", "PK6-301", "K301", "Faculty Assembly Hall B1", "PK6", "AUDITORIUM", 180, ["Audio System", "Laser Projector", "Video Conference", "AC"]),
    ("UVP-CONG", "UVP-01", "CONG", "Congress Aula Technicom", "UVP-TECHNICOM", "AUDITORIUM", 250, ["Simultaneous Translation", "Surround Sound", "Dual Projectors", "AC"]),

    # ── 6 Large Lecture Halls (100–150 seats) ──
    ("PK2-101", "PK2-101", "LH1", "PK2 Large Lecture Hall 1", "PK2", "LECTURE_HALL", 150, ["Projector", "Smartboard", "Audio System", "AC"]),
    ("PK2-102", "PK2-102", "LH2", "PK2 Algorithms Lecture Hall", "PK2", "LECTURE_HALL", 120, ["Projector", "Smartboard", "Audio System"]),
    ("PK6-LH2", "PK6-101", "PLH2", "PK6 Applied Informatics Hall", "PK6", "LECTURE_HALL", 110, ["Projector", "Audio System", "AC"]),
    ("L9-LH3", "L9-101", "LLH3", "L9 Main Campus Amphitheater", "L9", "LECTURE_HALL", 140, ["Projector", "Audio System", "Smartboard", "AC"]),
    ("BN32-LH4", "BN32-101", "BLH4", "BN32 FEI Central Lecture Hall", "BN32", "LECTURE_HALL", 130, ["Projector", "Audio System", "AC"]),
    ("N9-LH5", "N9-101", "NLH5", "N9 EkF Main Assembly Hall", "N9", "LECTURE_HALL", 100, ["Projector", "Audio System", "AC"]),

    # ── 14 Computer Labs (25–40 seats) ──
    ("PK2-CL1", "PK2-201", "PCL1", "Software Engineering Lab", "PK2", "COMPUTER_LAB", 35, ["35 PCs", "Projector", "AC"]),
    ("PK2-CL2", "PK2-202", "PCL2", "Cybersecurity & Forensics Lab", "PK2", "COMPUTER_LAB", 30, ["30 PCs", "Projector", "Network Isolation Switch"]),
    ("PK2-103", "PK2-103", "P103", "Cloud Computing & Systems Lab", "PK2", "COMPUTER_LAB", 35, ["35 PCs", "Projector", "AC"]),
    ("PK2-104", "PK2-104", "P104", "Advanced Programming Lab", "PK2", "COMPUTER_LAB", 30, ["30 PCs", "Projector", "AC"]),
    ("PK6-CL3", "PK6-102", "KCL3", "Operating Systems Lab", "PK6", "COMPUTER_LAB", 32, ["32 PCs", "Projector"]),
    ("PK6-CL4", "PK6-201", "KCL4", "Computer Networks Lab", "PK6", "COMPUTER_LAB", 30, ["30 PCs", "Cisco Routers", "Projector"]),
    ("PK6-CL5", "PK6-202", "KCL5", "Database Systems Studio", "PK6", "COMPUTER_LAB", 30, ["30 PCs", "Projector", "Smartboard"]),
    ("L9-CL6", "L9-201", "LCL6", "Cloud Architecture Lab", "L9", "COMPUTER_LAB", 30, ["30 PCs", "Projector", "AC"]),
    ("L9-CL7", "L9-202", "LCL7", "Distributed Systems Lab", "L9", "COMPUTER_LAB", 30, ["30 PCs", "Projector", "Server Rack"]),
    ("L9-CL8", "L9-301", "LCL8", "Artificial Intelligence Studio", "L9", "COMPUTER_LAB", 25, ["25 GPU Workstations", "Smartboard", "AC"]),
    ("BN32-CL9", "BN32-201", "BCL9", "Data Science & Analytics Lab", "BN32", "COMPUTER_LAB", 32, ["32 PCs", "Projector", "Smartboard"]),
    ("BN32-CL10", "BN32-202", "BCL10", "Web Technologies Lab", "BN32", "COMPUTER_LAB", 30, ["30 PCs", "Projector"]),
    ("N9-CL11", "N9-102", "NCL11", "Financial Informatics Lab", "N9", "COMPUTER_LAB", 30, ["30 PCs", "Projector"]),
    ("N9-CL12", "N9-201", "NCL12", "Business Analytics Studio", "N9", "COMPUTER_LAB", 30, ["30 PCs", "Smartboard"]),

    # ── 8 Hardware / Robotics Labs (20–30 seats) ──
    ("PK6-HW1", "PK6-203", "KHW1", "Embedded Systems & IoT Lab", "PK6", "HARDWARE_LAB", 24, ["Oscilloscopes", "Soldering Stations", "ARM Dev Boards", "AC"]),
    ("PK6-HW2", "PK6-204", "KHW2", "FPGA & Digital Logic Lab", "PK6", "HARDWARE_LAB", 24, ["FPGA Xilinx Boards", "Logic Analyzers", "Signal Generators"]),
    ("L9-ROB1", "L9-103", "LROB1", "Autonomous Robotics Arena", "L9", "HARDWARE_LAB", 22, ["Robotic Arms", "Mobile Rovers", "Overhead Tracking Cameras"]),
    ("L9-ROB2", "L9-104", "LROB2", "Mechatronics Testing Studio", "L9", "HARDWARE_LAB", 20, ["PLC Testbeds", "Pneumatic Trainers", "Industrial Sensors"]),
    ("BN32-IOT1", "BN32-102", "BIOT1", "Industrial IoT & Automation Lab", "BN32", "HARDWARE_LAB", 26, ["26 PCs", "Microcontroller Testbeds", "3D Printers"]),
    ("BN32-IOT2", "BN32-103", "BIOT2", "Cyber-Physical Systems Testbed", "BN32", "HARDWARE_LAB", 22, ["SCADA Simulators", "Hardware Firewalls", "CAN Bus Analyzers"]),
    ("UVP-ROB3", "UVP-201", "UROB3", "Advanced Robotics Prototyping Lab", "UVP-TECHNICOM", "HARDWARE_LAB", 25, ["KUKA Robot Arms", "Laser Cutters", "3D Scanners", "AC"]),
    ("UVP-HW4", "UVP-202", "UHW4", "Smart Manufacturing Testbed", "UVP-TECHNICOM", "HARDWARE_LAB", 20, ["CNC Stations", "Smart Conveyors", "Industrial Cobots"]),

    # ── 10 Seminar Rooms (25–35 seats) ──
    ("PK2-SR1", "PK2-301", "PSR1", "PK2 Informatics Seminar Room A", "PK2", "SEMINAR_ROOM", 35, ["Projector", "Whiteboard", "AC"]),
    ("PK2-SR2", "PK2-302", "PSR2", "PK2 Informatics Seminar Room B", "PK2", "SEMINAR_ROOM", 30, ["Smartboard", "Whiteboard"]),
    ("PK6-SR3", "PK6-302", "KSR3", "PK6 Seminar Room C", "PK6", "SEMINAR_ROOM", 35, ["Projector", "Whiteboard"]),
    ("L9-SR4", "L9-302", "LSR4", "L9 Mathematics Seminar Room D", "L9", "SEMINAR_ROOM", 35, ["Projector", "Whiteboard"]),
    ("L9-SR5", "L9-303", "LSR5", "L9 Cybernetics Seminar Room E", "L9", "SEMINAR_ROOM", 30, ["Smartboard", "Whiteboard"]),
    ("BN32-SR6", "BN32-301", "BSR6", "BN32 Seminar Room F", "BN32", "SEMINAR_ROOM", 35, ["Projector", "Whiteboard"]),
    ("BN32-SR7", "BN32-302", "BSR7", "BN32 Seminar Room G", "BN32", "SEMINAR_ROOM", 28, ["Smartboard", "Whiteboard"]),
    ("N9-SR8", "N9-301", "NSR8", "N9 Economics Seminar Room H", "N9", "SEMINAR_ROOM", 35, ["Projector", "Whiteboard"]),
    ("N9-SR9", "N9-302", "NSR9", "N9 Finance Seminar Room I", "N9", "SEMINAR_ROOM", 30, ["Whiteboard", "Projector"]),
    ("UVP-SR10", "UVP-301", "USR10", "Technicom Innovation Seminar Room", "UVP-TECHNICOM", "SEMINAR_ROOM", 32, ["Smartboard", "Hybrid Video Rig", "AC"]),

    # ── 4 Conference Rooms (16–24 seats) ──
    ("UVP-CR1", "UVP-401", "UCR1", "Technicom Executive Boardroom", "UVP-TECHNICOM", "CONFERENCE_ROOM", 24, ["Executive Table", "4K Video Conferencing", "Touch Display", "AC"]),
    ("PK2-CR2", "PK2-401", "PCR2", "FEI Dean's Conference Room", "PK2", "CONFERENCE_ROOM", 20, ["Conference Table", "Video Conference Bar", "AC"]),
    ("N9-CR3", "N9-401", "NCR3", "EkF Faculty Council Room", "N9", "CONFERENCE_ROOM", 18, ["Boardroom Table", "Polycom Video System", "Smartboard"]),
    ("L9-CR4", "L9-401", "LCR4", "Campus Rectorate Conference Hall", "L9", "CONFERENCE_ROOM", 22, ["Conference Table", "High-Def Displays", "Mics Array", "AC"]),

    # ── 4 Study Studios (15–20 seats) ──
    ("L9-ST1", "L9-501", "LST1", "Collaborative Innovation Pod", "L9", "STUDY_STUDIO", 18, ["Whiteboard Walls", "Movable Pods", "Smart Screen", "AC"]),
    ("PK2-ST2", "PK2-501", "PST2", "Student Project Incubation Studio", "PK2", "STUDY_STUDIO", 20, ["Idea Desks", "Presentation Screen", "High-Speed WiFi"]),
    ("BN32-ST3", "BN32-501", "BST3", "Digital Media Creation Studio", "BN32", "STUDY_STUDIO", 16, ["Sound Isolation", "Podcasting Mics", "Video Rig", "AC"]),
    ("UVP-ST4", "UVP-501", "UST4", "Startup Acceleration Studio", "UVP-TECHNICOM", "STUDY_STUDIO", 18, ["Agile Kanban Boards", "Lounge Workstations", "Screen Sharing Hub", "AC"]),
]

# ── 30 Lecturers Data across 5 Departments ───────────────────────────────────
LECTURERS_DATA = [
    # KPI (FEI)
    ("FAC101", "doc.novak@tuke.sk", "doc. Ing. Ján Novák, PhD.", "KPI", "Associate Professor & HoD", "KPI-302"),
    ("FAC102", "ing.kovac@tuke.sk", "Ing. Peter Kováč, PhD.", "KPI", "Assistant Professor", "KPI-202"),
    ("FAC103", "prof.balaz@tuke.sk", "prof. RNDr. Jozef Baláž, DrSc.", "KPI", "Professor of Informatics", "KPI-301"),
    ("FAC104", "doc.vargova@tuke.sk", "doc. Ing. Mária Vargová, PhD.", "KPI", "Associate Professor", "KPI-304"),
    ("FAC105", "ing.molnar@tuke.sk", "Ing. Tomáš Molnár, PhD.", "KPI", "Assistant Professor", "KPI-205"),
    ("FAC106", "doc.horvathova@tuke.sk", "doc. RNDr. Zuzana Horváthová, PhD.", "KPI", "Associate Professor", "KPI-305"),
    ("FAC107", "ing.lukac@tuke.sk", "Ing. Martin Lukáč, PhD.", "KPI", "Senior Lecturer", "KPI-206"),
    ("FAC108", "doc.szabo@tuke.sk", "doc. Ing. Štefan Szabó, PhD.", "KPI", "Associate Professor", "KPI-306"),
    # KKUI (FEI)
    ("FAC109", "prof.kollar@tuke.sk", "prof. Ing. Dušan Kollár, PhD.", "KKUI", "Professor of Cybernetics", "KKUI-308"),
    ("FAC110", "ing.nemeth@tuke.sk", "Ing. Rastislav Németh, PhD.", "KKUI", "Assistant Professor", "KKUI-208"),
    ("FAC112", "ing.polak@tuke.sk", "Ing. Michal Polák, PhD.", "KKUI", "Assistant Professor", "KKUI-210"),
    ("FAC113", "doc.durica@tuke.sk", "doc. Ing. Marek Ďurica, PhD.", "KKUI", "Associate Professor", "KKUI-310"),
    ("FAC114", "ing.krajnak@tuke.sk", "Ing. Richard Krajňák, PhD.", "KKUI", "Senior Lecturer", "KKUI-212"),
    ("FAC116", "ing.meszaros@tuke.sk", "Ing. Vladimír Mészáros, PhD.", "KKUI", "Assistant Professor", "KKUI-214"),
    # KEMT (FEI)
    ("FAC117", "doc.sevcik@tuke.sk", "doc. Ing. Gabriel Ševčík, PhD.", "KEMT", "Associate Professor", "KEMT-312"),
    ("FAC118", "ing.farkas@tuke.sk", "Ing. Norbert Farkaš, PhD.", "KEMT", "Lecturer", "KEMT-216"),
    ("FAC120", "ing.rusnak@tuke.sk", "Ing. Branislav Rusnák, PhD.", "KEMT", "Assistant Professor", "KEMT-218"),
    ("FAC121", "renata.kovacova@tuke.sk", "doc. Ing. Renáta Kováčová, PhD.", "KEMT", "Associate Professor", "KEMT-314"),
    ("FAC122", "patrik.simko@tuke.sk", "Ing. Patrik Šimko, PhD.", "KEMT", "Assistant Professor", "KEMT-220"),
    ("FAC123", "miroslav.blasko@tuke.sk", "doc. RNDr. Miroslav Blaško, PhD.", "KEMT", "Associate Professor", "KEMT-316"),
    # KF (EkF)
    ("FAC111", "doc.urban@tuke.sk", "doc. Ing. Pavol Urban, PhD.", "KF", "Associate Professor", "KF-201"),
    ("FAC115", "doc.hudak@tuke.sk", "doc. Ing. Marcel Hudák, PhD.", "KF", "Associate Professor", "KF-204"),
    ("FAC119", "doc.toth@tuke.sk", "doc. Ing. Alexander Tóth, PhD.", "KF", "Associate Professor", "KF-208"),
    ("FAC125", "stanislav.oravec@tuke.sk", "doc. Ing. Stanislav Oravec, PhD.", "KF", "Associate Professor", "KF-210"),
    ("FAC130", "samuel.palenik@tuke.sk", "Ing. Samuel Páleník, PhD.", "KF", "Assistant Professor", "KF-212"),
    # KRaM (SjF)
    ("FAC124", "lukas.novotny@tuke.sk", "Ing. Lukáš Novotný, PhD.", "KRaM", "Lecturer in Robotics", "KRAM-222"),
    ("FAC126", "daniel.kolesar@tuke.sk", "Ing. Daniel Kolesár, PhD.", "KRaM", "Assistant Professor", "KRAM-224"),
    ("FAC127", "jaroslav.sedlak@tuke.sk", "doc. Ing. Jaroslav Sedlák, PhD.", "KRaM", "Associate Professor", "KRAM-318"),
    ("FAC128", "juraj.bartos@tuke.sk", "Ing. Juraj Bartoš, PhD.", "KRaM", "Lecturer", "KRAM-226"),
    ("FAC129", "igor.kocis@tuke.sk", "doc. Ing. Igor Kočiš, PhD.", "KRaM", "Associate Professor", "KRAM-320"),
]

# ── Scaled Curriculum Courses across 11 Programs + 20 Open Electives (All 20 ECTS) ──
# Tuple: (code, abbreviation, title, term, course_type, prereq_code, language, year, program_code, is_compulsory)
COURSES_DATA = [
    # ── BC-INF (FEI, KPI) ──
    ("23INF501", "NET", "Computer Networks", "WT", "CORE", None, "SK", 1, "BC-INF", True),
    ("23INF502", "OS", "Operating Systems", "WT", "CORE", None, "SK", 1, "BC-INF", True),
    ("23INF103", "PRG1", "Procedural Programming in C", "WT", "CORE", None, "SK", 1, "BC-INF", True),
    ("23INF104", "MAT1", "Discrete Mathematics", "WT", "ELECTIVE", None, "SK", 1, "BC-INF", False),
    ("23INF106", "DBS", "Database Systems", "WT", "ELECTIVE", None, "SK", 1, "BC-INF", False),
    ("23INF107", "ALG", "Algorithms & Data Structures", "WT", "ELECTIVE", None, "SK", 1, "BC-INF", False),
    ("23INF108", "LIN", "Linear Algebra & Calculus", "WT", "ELECTIVE", None, "SK", 1, "BC-INF", False),
    ("23INF503", "CLOUD", "Cloud Computing Architecture", "ST", "ELECTIVE", "23INF501", "EN", 1, "BC-INF", False),
    ("23INF112", "OOP", "Object-Oriented Programming (Java)", "ST", "ELECTIVE", "23INF103", "SK", 1, "BC-INF", False),
    ("23INF113", "WEB", "Web Technologies & Architectures", "ST", "ELECTIVE", "23INF103", "SK", 1, "BC-INF", False),
    ("23INF114", "STA", "Probability & Mathematical Statistics", "ST", "ELECTIVE", "23INF108", "SK", 1, "BC-INF", False),

    # ── BC-CYB (FEI, KKUI) ──
    ("23CYB101", "CYB-FND", "Cybernetics & Systems Theory", "WT", "CORE", None, "SK", 1, "BC-CYB", True),
    ("23INF115", "SEC", "Information & Cyber Security", "WT", "CORE", None, "EN", 1, "BC-CYB", True),
    ("23INF207", "CRY", "Cryptography & Secure Protocols", "WT", "CORE", None, "EN", 1, "BC-CYB", True),
    ("23INF231", "SEC2", "Applied Cryptography & Network Security", "WT", "ELECTIVE", "23INF115", "EN", 1, "BC-CYB", False),
    ("23INF138", "LINUX", "Advanced Linux Shell Scripting", "WT", "ELECTIVE", None, "SK", 1, "BC-CYB", False),
    ("23INF210", "K8S", "Cloud Native Infrastructure & Kubernetes", "WT", "ELECTIVE", None, "EN", 1, "BC-CYB", False),
    ("23INF213", "SOC", "Cyber Defense & Incident Response", "ST", "ELECTIVE", None, "EN", 1, "BC-CYB", False),
    ("23INF217", "BC", "Blockchain Technologies & Smart Contracts", "ST", "ELECTIVE", None, "EN", 1, "BC-CYB", False),

    # ── BC-AI (FEI, KKUI) ──
    ("23AI101", "AI-FND", "Foundations of Artificial Intelligence", "WT", "CORE", None, "EN", 1, "BC-AI", True),
    ("23INF116", "AI", "Artificial Intelligence Principles", "WT", "CORE", None, "EN", 1, "BC-AI", True),
    ("23INF203", "ML", "Machine Learning & Data Mining", "WT", "CORE", None, "EN", 1, "BC-AI", True),
    ("23INF211", "DL", "Deep Learning & Neural Networks", "ST", "ELECTIVE", "23INF203", "EN", 1, "BC-AI", False),
    ("23INF137", "PYT", "Python for Scientific Computing", "WT", "ELECTIVE", None, "EN", 1, "BC-AI", False),
    ("23INF139", "ETH", "Ethics in Artificial Intelligence", "WT", "ELECTIVE", None, "EN", 1, "BC-AI", False),
    ("23INF208", "BDA", "Big Data Analytics & Spark", "WT", "ELECTIVE", None, "EN", 1, "BC-AI", False),
    ("23INF218", "NLP", "Natural Language Processing", "ST", "ELECTIVE", "23INF203", "EN", 1, "BC-AI", False),

    # ── BC-CE (FEI, KEMT) ──
    ("23CE101", "DIG-SYS", "Digital Systems & Logic Design", "WT", "CORE", None, "SK", 1, "BC-CE", True),
    ("23INF105", "ARCH", "Computer Systems Architecture", "WT", "CORE", None, "EN", 1, "BC-CE", True),
    ("23INF204", "PAR", "Parallel & High Performance Computing", "WT", "CORE", None, "SK", 1, "BC-CE", True),
    ("23INF109", "LOG", "Digital Electronics & Logic", "WT", "ELECTIVE", None, "SK", 1, "BC-CE", False),
    ("23INF209", "IOT", "Internet of Things & Embedded Systems", "WT", "ELECTIVE", None, "SK", 1, "BC-CE", False),
    ("23INF240", "EDGE", "Edge Computing & IoT Architecture", "ST", "ELECTIVE", None, "EN", 1, "BC-CE", False),
    ("23INF232", "ARCH2", "Advanced Cloud System Architecture", "ST", "ELECTIVE", None, "EN", 1, "BC-CE", False),

    # ── BC-FBI (EkF, KF) ──
    ("23FBI101", "FIN-IT", "Financial Information Systems", "WT", "CORE", None, "SK", 1, "BC-FBI", True),
    ("23FBI102", "BNK-IT", "Electronic Banking & Payment Technologies", "WT", "CORE", None, "SK", 1, "BC-FBI", True),
    ("23FBI103", "ACC-IT", "Accounting Information Systems", "WT", "CORE", None, "SK", 1, "BC-FBI", True),
    ("23INF110", "LAW", "Information Society & Law", "WT", "ELECTIVE", None, "EN", 1, "BC-FBI", False),
    ("23INF239", "FIN", "Financial Engineering & Algorithmic Trading", "ST", "ELECTIVE", None, "EN", 1, "BC-FBI", False),
    ("23FBI201", "RISK", "Financial Risk Modeling & Analytics", "WT", "ELECTIVE", None, "SK", 1, "BC-FBI", False),
    ("23FBI202", "AUDIT", "IT Auditing in Financial Institutions", "ST", "ELECTIVE", None, "SK", 1, "BC-FBI", False),

    # ── BC-ROB (SjF, KRaM) ──
    ("23ROB101", "ROB-FND", "Robotics & Automation Fundamentals", "WT", "CORE", None, "SK", 1, "BC-ROB", True),
    ("23ROB102", "KIN-DYN", "Robot Kinematics & Dynamics", "WT", "CORE", None, "SK", 1, "BC-ROB", True),
    ("23INF238", "ROB", "Autonomous Mobile Robotics", "WT", "CORE", None, "SK", 1, "BC-ROB", True),
    ("23INF142", "GAME", "Game Engine Architecture & 3D Math", "ST", "ELECTIVE", None, "EN", 1, "BC-ROB", False),
    ("23INF143", "RUST", "Systems Programming in Rust", "ST", "ELECTIVE", None, "EN", 1, "BC-ROB", False),
    ("23ROB201", "IND-ROB", "Industrial Manipulators & PLC Systems", "WT", "ELECTIVE", None, "SK", 1, "BC-ROB", False),
    ("23ROB202", "MECH", "Sensors & Actuators in Robotics", "ST", "ELECTIVE", None, "SK", 1, "BC-ROB", False),

    # ── ING-IS (FEI, KKUI) ──
    ("23IS101", "KNOW-ENG", "Knowledge Engineering & Ontologies", "WT", "CORE", None, "EN", 1, "ING-IS", True),
    ("23IS102", "COG-SYS", "Cognitive Systems & Perception", "WT", "CORE", None, "EN", 1, "ING-IS", True),
    ("23INF235", "MLOPS", "Machine Learning Operations & Pipelines", "WT", "CORE", None, "EN", 1, "ING-IS", True),
    ("23IS201", "EVOL-COMP", "Evolutionary Computing & Swarm Intelligence", "WT", "ELECTIVE", None, "EN", 1, "ING-IS", False),
    ("23INF236", "BIO", "Bioinformatics & Computational Biology", "WT", "ELECTIVE", None, "EN", 1, "ING-IS", False),
    ("23IS202", "SEM-WEB", "Semantic Web Technologies", "ST", "ELECTIVE", None, "EN", 1, "ING-IS", False),

    # ── ING-SE (FEI, KPI) ──
    ("23INF133", "SWE1", "Software Engineering Fundamentals", "WT", "CORE", None, "SK", 1, "ING-SE", True),
    ("23INF201", "ASE", "Advanced Software Engineering", "WT", "CORE", None, "EN", 1, "ING-SE", True),
    ("23INF212", "DEVOPS", "DevOps Automation & CI/CD", "WT", "CORE", None, "EN", 1, "ING-SE", True),
    ("23INF140", "GIT", "Version Control Systems & GitOps", "ST", "ELECTIVE", None, "EN", 1, "ING-SE", False),
    ("23INF233", "GO", "Concurrent Programming in Go", "WT", "ELECTIVE", None, "EN", 1, "ING-SE", False),
    ("23SE201", "ARCH-PAT", "Enterprise Architecture & Design Patterns", "WT", "ELECTIVE", None, "EN", 1, "ING-SE", False),
    ("23SE202", "QA-TEST", "Automated Software Quality Assurance & Testing", "ST", "ELECTIVE", None, "SK", 1, "ING-SE", False),

    # ── ING-DS (FEI, KPI) ──
    ("23INF134", "DIS", "Distributed Information Systems", "WT", "CORE", None, "SK", 1, "ING-DS", True),
    ("23INF135", "DB2", "Relational Database Implementation", "WT", "CORE", None, "SK", 1, "ING-DS", True),
    ("23INF202", "DS", "Distributed Systems & Microservices", "WT", "CORE", None, "EN", 1, "ING-DS", True),
    ("23INF206", "DBS2", "Database Systems Optimization & NoSQL", "WT", "ELECTIVE", None, "SK", 1, "ING-DS", False),
    ("23INF234", "KAFKA", "Event Streaming with Apache Kafka", "WT", "ELECTIVE", None, "EN", 1, "ING-DS", False),
    ("23DS201", "STAT-ML", "Advanced Statistical Modeling & Inference", "WT", "ELECTIVE", None, "EN", 1, "ING-DS", False),
    ("23DS202", "DATA-VIS", "High-Dimensional Data Visualization", "ST", "ELECTIVE", None, "EN", 1, "ING-DS", False),

    # ── ING-FM (EkF, KF) ──
    ("23FM101", "FINTECH", "FinTech Architecture & Quantitative Finance", "WT", "CORE", None, "EN", 1, "ING-FM", True),
    ("23FM102", "CORP-FIN", "Corporate Valuation & Capital Markets", "WT", "CORE", None, "SK", 1, "ING-FM", True),
    ("23INF214", "EIS", "Enterprise Information Systems", "WT", "CORE", None, "SK", 1, "ING-FM", True),
    ("23FM201", "ALGO-TRADE", "Algorithmic Trading & High Frequency Systems", "WT", "ELECTIVE", None, "EN", 1, "ING-FM", False),
    ("23FM202", "REGTECH", "RegTech, AML & Compliance Analytics", "ST", "ELECTIVE", None, "EN", 1, "ING-FM", False),
    ("23FM203", "PORT-MGT", "Portfolio Management & Asset Pricing", "WT", "ELECTIVE", None, "SK", 1, "ING-FM", False),

    # ── ING-ASM (SjF, KRaM) ──
    ("23ASM101", "MECH-DES", "Advanced Mechatronic Systems Design", "WT", "CORE", None, "SK", 1, "ING-ASM", True),
    ("23ASM102", "CTRL-SYS", "Nonlinear & Adaptive Control Systems", "WT", "CORE", None, "EN", 1, "ING-ASM", True),
    ("23ASM103", "SENSOR-FUS", "Multi-Sensor Fusion & SLAM", "WT", "CORE", None, "EN", 1, "ING-ASM", True),
    ("23ASM201", "DRONE-SYS", "Autonomous Aerial Vehicles & Drones", "WT", "ELECTIVE", None, "EN", 1, "ING-ASM", False),
    ("23ASM202", "ACT-DRV", "Smart Actuators & Electric Drives", "ST", "ELECTIVE", None, "SK", 1, "ING-ASM", False),
    ("23ASM203", "HIL-SIM", "Hardware-in-the-Loop Simulation & Testing", "WT", "ELECTIVE", None, "EN", 1, "ING-ASM", False),

    # ── 20 University-Wide Open Electives (All 20 ECTS) ──
    ("23OE101", "OE-ENG", "Technical English & Academic Writing", "WT", "OPEN_ELECTIVE", None, "EN", 1, None, False),
    ("23OE102", "OE-GER", "Technical German for Engineers", "WT", "OPEN_ELECTIVE", None, "SK", 1, None, False),
    ("23OE103", "OE-ECO", "Fundamentals of Business & Managerial Economics", "WT", "OPEN_ELECTIVE", None, "SK", 1, None, False),
    ("23OE104", "OE-LAW", "Intellectual Property & Patent Law in Technology", "WT", "OPEN_ELECTIVE", None, "SK", 1, None, False),
    ("23OE105", "OE-ETH", "Bioethics & Environmental Sustainability", "WT", "OPEN_ELECTIVE", None, "EN", 1, None, False),
    ("23OE106", "OE-PM", "Agile Project Management & Scrum Master", "ST", "OPEN_ELECTIVE", None, "EN", 1, None, False),
    ("23OE107", "OE-FIN", "Personal Finance & Investment Strategies", "ST", "OPEN_ELECTIVE", None, "SK", 1, None, False),
    ("23OE108", "OE-COM", "Interpersonal Communication & Negotiation", "ST", "OPEN_ELECTIVE", None, "SK", 1, None, False),
    ("23OE109", "OE-SOC", "Sociology of Work & Technology Trends", "ST", "OPEN_ELECTIVE", None, "SK", 1, None, False),
    ("23OE110", "OE-CYB", "Digital Safety & Privacy in Modern Society", "ST", "OPEN_ELECTIVE", None, "EN", 1, None, False),
    ("23OE111", "OE-ENT", "Technology Entrepreneurship & Startup Incubation", "WT", "OPEN_ELECTIVE", None, "EN", 2, None, False),
    ("23OE112", "OE-ERG", "Ergonomics & Human Factors in Workplace Design", "WT", "OPEN_ELECTIVE", None, "SK", 2, None, False),
    ("23OE113", "OE-MED", "Media Literacy & Critical Thinking", "WT", "OPEN_ELECTIVE", None, "SK", 2, None, False),
    ("23OE114", "OE-DAT", "Data Literacy & Visualization for Public Decisions", "WT", "OPEN_ELECTIVE", None, "EN", 2, None, False),
    ("23OE115", "OE-LEAD", "Leadership & Team Dynamics in Engineering", "WT", "OPEN_ELECTIVE", None, "SK", 2, None, False),
    ("23OE116", "OE-CSR", "Corporate Social Responsibility & Green IT", "ST", "OPEN_ELECTIVE", None, "EN", 2, None, False),
    ("23OE117", "OE-PSY", "Workplace Psychology & Stress Management", "ST", "OPEN_ELECTIVE", None, "SK", 2, None, False),
    ("23OE118", "OE-GIS", "Introduction to Geographic Information Systems (GIS)", "ST", "OPEN_ELECTIVE", None, "EN", 2, None, False),
    ("23OE119", "OE-DES", "Design Thinking & Creative Innovation", "ST", "OPEN_ELECTIVE", None, "EN", 2, None, False),
    ("23OE120", "OE-SVK", "Slovak Culture & Professional Intercultural Contexts", "ST", "OPEN_ELECTIVE", None, "SK", 2, None, False),
]

def _hash_password(raw_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(raw_password.encode("utf-8"), salt).decode("utf-8")


def generate_default_syllabus_pdf(course_code: str, course_title: str, credits: int, dept_name: str, out_path: str):
    """Generates an authentic, valid 1-page TUKE institutional syllabus PDF with %PDF magic bytes."""
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    doc = SimpleDocTemplate(out_path, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()
    story = []

    header_style = ParagraphStyle(
        'HeaderStyle',
        parent=styles['Heading1'],
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#0f172a"),
        alignment=1
    )
    sub_style = ParagraphStyle(
        'SubStyle',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#475569"),
        alignment=1
    )
    story.append(Paragraph("TECHNICAL UNIVERSITY OF KOŠICE (TUKE)", header_style))
    story.append(Paragraph(f"Modular Academic Information System &bull; {dept_name}", sub_style))
    story.append(Spacer(1, 15))

    title_style = ParagraphStyle(
        'TitleStyle',
        parent=styles['Heading2'],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#1e3a8a"),
    )
    story.append(Paragraph(f"Course Syllabus: {course_code} - {course_title}", title_style))
    story.append(Spacer(1, 10))

    meta_data = [
        [Paragraph("<b>Course Code:</b>", styles['Normal']), Paragraph(course_code, styles['Normal']),
         Paragraph("<b>ECTS Credits:</b>", styles['Normal']), Paragraph(f"{credits} ECTS", styles['Normal'])],
        [Paragraph("<b>Academic Year:</b>", styles['Normal']), Paragraph("2026/2027", styles['Normal']),
         Paragraph("<b>Language:</b>", styles['Normal']), Paragraph("Slovak / English", styles['Normal'])],
        [Paragraph("<b>Department:</b>", styles['Normal']), Paragraph(dept_name, styles['Normal']),
         Paragraph("<b>Assessment:</b>", styles['Normal']), Paragraph("100% (Exam + Continuous)", styles['Normal'])],
    ]
    meta_table = Table(meta_data, colWidths=[95, 165, 95, 155])
    meta_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#f8fafc")),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#cbd5e1")),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 12))

    body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=9, leading=13, textColor=colors.HexColor("#334155"))
    story.append(Paragraph("<b>Course Description & Objectives:</b>", styles['Heading3']))
    story.append(Paragraph(f"This official syllabus defines the academic curriculum, expected learning competencies, laboratory practicums, and grading policies for {course_code} ({course_title}) at the Technical University of Košice. Students develop deep conceptual and practical competencies aligned with European Qualifications Framework (EQF) guidelines.", body_style))
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>Curriculum Breakdown:</b>", styles['Heading3']))
    weeks_data = [
        ["Week", "Core Lecture Topics", "Laboratory & Practicum Work"],
        ["1-2", "Foundational Principles & Architecture", "Environment configuration & dev tooling"],
        ["3-5", "Core Theoretical Concepts & Algorithms", "Guided implementation & problem sets"],
        ["6-8", "System Design & Performance Analysis", "Midterm assessment & hands-on practicals"],
        ["9-11", "Advanced Topics & Applied Integration", "Collaborative project workshops"],
        ["12-14", "Synthesis, Case Studies & Exam Preparation", "Project presentations & final review"],
    ]
    curriculum_table = Table(weeks_data, colWidths=[55, 255, 200])
    curriculum_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#1e293b")),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#cbd5e1")),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor("#f1f5f9")]),
        ('PADDING', (0,0), (-1,-1), 4),
        ('FONTSIZE', (0,0), (-1,-1), 8),
    ]))
    story.append(curriculum_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>Grading Scale (ECTS):</b>", styles['Heading3']))
    grading_data = [
        ["A (Excellent)", "B (Very Good)", "C (Good)", "D (Satisfactory)", "E (Sufficient)", "FX (Fail)"],
        ["91 - 100%", "81 - 90%", "71 - 80%", "61 - 70%", "51 - 60%", "0 - 50%"]
    ]
    grading_table = Table(grading_data, colWidths=[85, 85, 85, 85, 85, 85])
    grading_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#e2e8f0")),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#94a3b8")),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('PADDING', (0,0), (-1,-1), 4),
        ('FONTSIZE', (0,0), (-1,-1), 8),
    ]))
    story.append(grading_table)

    doc.build(story)


def _seed_user_profile(user: User, is_student: bool, roll: str, user_num: int, year: int = 1):
    """Seed institutional demographic profile for user."""
    card_prefix = "S421" if is_student else "Z421"
    dob_year = 2005 if year == 1 else (2004 if is_student else 1978)
    profile = UserProfile(
        user_id=user.id,
        chip_card_number=f"{card_prefix}00{user_num:04d}{user.id:02d}",
        student_number=roll,
        study_number=f"BC-2023-{user.id:04d}" if is_student else f"EMP-FEI-{user.id:03d}",
        birth_date=f"15.05.{dob_year}",
        place_of_birth="Košice, Slovenská republika",
        personal_id_number=f"{str(dob_year)[2:]}0515/{1000 + user.id:04d}",
        id_card_number=f"EA{200000 + user.id:06d}",
        passport_number=f"P{70000000 + user.id:08d}",
        citizenship="Slovenská republika (SR)",
        marital_status="Slobodný / Slobodná" if is_student else "Ženatý / Vydatá",
        health_status="Spôsobilý na štúdium (Class A - bez obmedzení)" if is_student else "Zdravotne spôsobilý",
        permanent_address="Letná 9, 042 00 Košice, Slovenská republika",
        correspondence_address="Vysokoškolská 4, Študentský domov TUKE, 040 01 Košice" if is_student else "Letná 9, Kancelária FEI, 042 00 Košice",
        phone=f"+421 905 {100 + user.id:03d} {200 + user.id:03d}",
        email=user.email,
    )
    db.session.add(profile)


def seed_database(app=None, force: bool = False):
    random.seed(2026)
    logger.info("[seeder] Starting TUKE institutional database seed (Enterprise scaled)...")

    # If force re-seed requested, truncate all tables in safe reverse order
    if force:
        logger.info("[seeder] Force re-seed: clearing existing records...")
        db.session.execute(text("PRAGMA foreign_keys = OFF;"))
        db.session.execute(text("DROP TRIGGER IF EXISTS prevent_audit_delete;"))
        db.session.execute(text("DROP TRIGGER IF EXISTS prevent_audit_update;"))
        for tbl in reversed(db.metadata.sorted_tables):
            db.session.execute(tbl.delete())
        db.session.execute(text('''
            CREATE TRIGGER IF NOT EXISTS prevent_audit_update
            BEFORE UPDATE ON audit_logs
            BEGIN
                SELECT RAISE(ABORT, 'Audit logs are immutable and cannot be modified');
            END;
        '''))
        db.session.execute(text('''
            CREATE TRIGGER IF NOT EXISTS prevent_audit_delete
            BEFORE DELETE ON audit_logs
            BEGIN
                SELECT RAISE(ABORT, 'Audit logs are immutable and cannot be deleted');
            END;
        '''))
        db.session.execute(text("PRAGMA foreign_keys = ON;"))
        db.session.commit()
    else:
        # Check if already populated
        admin_user = User.query.filter_by(institutional_id="ADM001").first()
        if admin_user:
            logger.info("[seeder] Database already populated (ADM001 exists). Skipping seed.")
            return

    # 1. Roles
    role_names = ["STUDENT", "LECTURER", "ACADEMIC_OFFICE", "ID_ADMIN"]
    roles = {}
    for r_name in role_names:
        r = Role.query.filter_by(name=r_name).first()
        if not r:
            r = Role(name=r_name, description=f"Institutional role: {r_name}")
            db.session.add(r)
            db.session.flush()
        roles[r_name] = r

    password_hash = _hash_password("Mais@2026")

    # 2. Base Administrative Users
    users = {}
    admin_u = User(institutional_id="ADM001", email="admin@tuke.sk", full_name="System Administrator", password_hash=password_hash, role_id=roles["ID_ADMIN"].id, is_active=True, mfa_enabled=True, mfa_secret_enc=DEV_ADMIN_MFA_SECRET, phone_enc="+421-55-602-1110")
    ao_u = User(institutional_id="AO001", email="office@tuke.sk", full_name="TUKE Study Office / Examination Board", password_hash=password_hash, role_id=roles["ACADEMIC_OFFICE"].id, is_active=True, mfa_enabled=True, mfa_secret_enc=DEV_AO_MFA_SECRET, phone_enc="+421-55-602-1111")
    db.session.add_all([admin_u, ao_u])
    db.session.flush()
    users["ADM001"] = admin_u
    users["AO001"] = ao_u

    # 3. User Scopes (ABAC)
    scope_admin = UserScope(user_id=admin_u.id, scope_type="SCHOOL", scope_value="ALL", granted_by=admin_u.id, reason="Superuser root administrative scope")
    db.session.add(scope_admin)

    # 4. Schools & Departments
    def get_or_create_school(code, name):
        s = School.query.filter_by(code=code).first()
        if not s:
            s = School(code=code, name=name, is_archived=False)
            db.session.add(s)
            db.session.flush()
        return s

    fei = get_or_create_school("FEI", "Faculty of Electrical Engineering and Informatics (FEI)")
    ekf = get_or_create_school("EkF", "Faculty of Economics (EkF)")
    sjf = get_or_create_school("SjF", "Faculty of Mechanical Engineering (SjF)")

    def get_or_create_dept(school_id, code, name):
        d = Department.query.filter_by(code=code).first()
        if not d:
            d = Department(school_id=school_id, code=code, name=name, is_archived=False)
            db.session.add(d)
            db.session.flush()
        return d

    dept_kpi = get_or_create_dept(fei.id, "KPI", "Department of Computers and Informatics (KPI)")
    dept_kkui = get_or_create_dept(fei.id, "KKUI", "Department of Cybernetics and Artificial Intelligence (KKUI)")
    dept_kemt = get_or_create_dept(fei.id, "KEMT", "Department of Electronics and Multimedia Telecommunications (KEMT)")
    dept_kf = get_or_create_dept(ekf.id, "KF", "Department of Finance (KF)")
    dept_kram = get_or_create_dept(sjf.id, "KRaM", "Department of Robotics and Mechatronics (KRaM)")

    depts_map = {
        "KPI": dept_kpi,
        "KKUI": dept_kkui,
        "KEMT": dept_kemt,
        "KF": dept_kf,
        "KRaM": dept_kram,
    }

    # 5. Programs (Comprehensive TUKE Bachelor's & Master's Degrees: 4 Semesters, 200 ECTS)
    def get_or_create_program(dept_id, code, name, level, duration_semesters=4, total_credits=200):
        prog = Program.query.filter_by(code=code).first()
        if not prog:
            prog = Program(
                department_id=dept_id,
                code=code,
                name=name,
                level=level,
                duration_semesters=duration_semesters,
                total_credits_required=total_credits,
                grading_regulation=json.dumps({"regulation": "2026", "pass_mark": 50, "attendance_min": 75}),
                is_archived=False,
            )
            db.session.add(prog)
            db.session.flush()
        else:
            prog.department_id = dept_id
            prog.name = name
            prog.level = level
            prog.duration_semesters = duration_semesters
            prog.total_credits_required = total_credits
            db.session.flush()
        return prog

    # Bachelor's Degrees (UG):
    bc_inf = get_or_create_program(dept_kpi.id, "BC-INF", "B.Sc. Informatics (BC-INF)", "UG", 4, 200)
    bc_cyb = get_or_create_program(dept_kpi.id, "BC-CYB", "B.Sc. Cybersecurity (BC-CYB)", "UG", 4, 200)
    bc_ai  = get_or_create_program(dept_kkui.id, "BC-AI", "B.Sc. Artificial Intelligence (BC-AI)", "UG", 4, 200)
    bc_ce  = get_or_create_program(dept_kemt.id, "BC-CE", "B.Sc. Computer Engineering (BC-CE)", "UG", 4, 200)
    bc_fbi = get_or_create_program(dept_kf.id, "BC-FBI", "B.Sc. Finance, Banking & Investment (BC-FBI)", "UG", 4, 200)
    bc_rob = get_or_create_program(dept_kram.id, "BC-ROB", "B.Sc. Industrial Robotics & Automation (BC-ROB)", "UG", 4, 200)

    # Master's Degrees (PG):
    ing_is  = get_or_create_program(dept_kkui.id, "ING-IS", "M.Sc. Intelligent Systems (ING-IS)", "PG", 4, 200)
    ing_se  = get_or_create_program(dept_kpi.id, "ING-SE", "M.Sc. Software Engineering (ING-SE)", "PG", 4, 200)
    ing_ds  = get_or_create_program(dept_kpi.id, "ING-DS", "M.Sc. Data Science & Analytics (ING-DS)", "PG", 4, 200)
    ing_fm  = get_or_create_program(dept_kf.id, "ING-FM", "M.Sc. Financial Management & FinTech (ING-FM)", "PG", 4, 200)
    ing_asm = get_or_create_program(dept_kram.id, "ING-ASM", "M.Sc. Autonomous Systems & Mechatronics (ING-ASM)", "PG", 4, 200)

    all_programs = [
        bc_inf, bc_cyb, bc_ai, bc_ce, bc_fbi, bc_rob,
        ing_is, ing_se, ing_ds, ing_fm, ing_asm
    ]

    # 6. 4 Semesters for 2-Year Program
    def get_or_create_semester(code, start_date, end_date, is_active=False, registration_locked=False, elective_window_open=False, ew_start=None, ew_end=None):
        sem = Semester.query.filter_by(code=code).first()
        if not sem:
            sem = Semester(
                code=code,
                start_date=start_date,
                end_date=end_date,
                is_active=is_active,
                registration_locked=registration_locked,
                elective_window_open=elective_window_open,
                elective_window_start=ew_start,
                elective_window_end=ew_end,
            )
            db.session.add(sem)
            db.session.flush()
        else:
            sem.start_date = start_date
            sem.end_date = end_date
            sem.is_active = is_active
            sem.registration_locked = registration_locked
            sem.elective_window_open = elective_window_open
            sem.elective_window_start = ew_start
            sem.elective_window_end = ew_end
            db.session.flush()
        return sem

    sem_odd = Semester.query.filter_by(code="2026-ODD").first()
    if sem_odd:
        sem_odd.code = "2026-WT"
        db.session.flush()

    sem_2026_wt = get_or_create_semester("2026-WT", date(2026, 9, 15), date(2027, 1, 31), is_active=True, registration_locked=True, elective_window_open=False, ew_start=datetime(2026, 6, 15, 9, 0), ew_end=datetime(2026, 7, 15, 23, 59))
    sem_2027_st = get_or_create_semester("2027-ST", date(2027, 2, 15), date(2027, 6, 30), is_active=False, registration_locked=False, elective_window_open=True, ew_start=datetime(2026, 12, 1, 9, 0), ew_end=datetime(2027, 2, 10, 23, 59))
    sem_2027_wt = get_or_create_semester("2027-WT", date(2027, 9, 15), date(2028, 1, 31), is_active=False, registration_locked=False, elective_window_open=False)
    sem_2028_st = get_or_create_semester("2028-ST", date(2028, 2, 15), date(2028, 6, 30), is_active=False, registration_locked=False, elective_window_open=False)

    # 7. Seed 30 Lecturers (FAC101-FAC130) + Demographics Profile
    lecturer_profiles = {}
    for idx_l, (code, email, name, d_code, desig, off) in enumerate(LECTURERS_DATA, start=1):
        d_obj = depts_map.get(d_code, dept_kpi)
        u = User(institutional_id=code, email=email, full_name=name, password_hash=password_hash, role_id=roles["LECTURER"].id, is_active=True, mfa_enabled=False, phone_enc="+421-55-602-1112")
        db.session.add(u)
        db.session.flush()
        users[code] = u

        lp = LecturerProfile(user_id=u.id, staff_code=code, department_id=d_obj.id, designation=desig, office_room=off)
        db.session.add(lp)
        db.session.flush()
        lecturer_profiles[code] = lp

        _seed_user_profile(u, is_student=False, roll=code, user_num=idx_l, year=1)

    logger.info("  Seeded 30 Lecturers (FAC101-FAC130) with demographic profiles across 5 departments")

    # 8. Seed 240 Students (23INF001-23INF240) across all 11 degrees and all 4 stages of study
    student_profiles = {}
    slovak_surnames = ["Horváth", "Tóth", "Kováč", "Varga", "Nagy", "Baláž", "Molnár", "Szabó", "Lukáč", "Kučera", "Novák", "Krajňák", "Polák", "Rusnák", "Urban", "Hudák", "Farkaš", "Mészáros", "Ševčík", "Ďurica"]
    slovak_firstnames = ["Martin", "Elena", "Michal", "Zuzana", "Peter", "Lucia", "Tomáš", "Katarína", "Jakub", "Veronika", "Marek", "Simona", "Filip", "Dominika", "Patrik", "Kristína", "Matej", "Lenka", "Richard", "Barbora"]

    for idx in range(1, 241):
        inst_id = f"23INF{idx:03d}"
        if inst_id == "23INF001":
            full_name = "Martin Horváth"
            email = "martin.horvath@student.tuke.sk"
            year = 1
            sem_num = 1
            group = "1-INF-A"
            assigned_prog = bc_inf
        elif inst_id == "23INF002":
            full_name = "Elena Tóthová"
            email = "elena.tothova@student.tuke.sk"
            year = 1
            sem_num = 1
            group = "1-INF-A"
            assigned_prog = bc_inf
        else:
            fn = slovak_firstnames[(idx * 7) % len(slovak_firstnames)]
            sn = slovak_surnames[(idx * 13) % len(slovak_surnames)]
            if fn in ["Elena", "Zuzana", "Lucia", "Katarína", "Veronika", "Simona", "Dominika", "Kristína", "Lenka", "Barbora"]:
                full_name = f"{fn} {sn}ová"
            else:
                full_name = f"{fn} {sn}"
            email = f"{fn.lower()}.{sn.lower()}{idx}@student.tuke.sk"

            # 4 Stages of Study:
            if idx <= 60:
                year = 1
                sem_num = 1
            elif idx <= 120:
                year = 1
                sem_num = 2
            elif idx <= 180:
                year = 2
                sem_num = 3
            else:
                year = 2
                sem_num = 4

            # Evenly distribute students across all 11 degrees
            # (Reserve first students of each stage to BC-INF to guarantee 1-INF-A, 1-INF-B, 2-INF-A, 2-INF-B)
            if idx in range(1, 31) or idx in range(61, 91):
                assigned_prog = bc_inf if idx in [1, 2, 3, 4, 5, 61, 62, 63, 64, 65] else all_programs[idx % len(all_programs)]
            elif idx in range(31, 61) or idx in range(91, 121):
                assigned_prog = bc_inf if idx in [31, 32, 33, 91, 92, 93] else all_programs[idx % len(all_programs)]
            elif idx in range(121, 151) or idx in range(181, 211):
                assigned_prog = bc_inf if idx in [121, 122, 123, 181, 182, 183] else all_programs[idx % len(all_programs)]
            else:
                assigned_prog = bc_inf if idx in [151, 152, 153, 211, 212, 213] else all_programs[idx % len(all_programs)]

            p_short = assigned_prog.code.split("-")[-1]
            sec = "A" if (idx % 2 == 1) else "B"
            group = f"{year}-{p_short}-{sec}"
            if assigned_prog.code == "BC-INF":
                if year == 1:
                    group = "1-INF-A" if (idx <= 30 or (idx >= 61 and idx <= 90)) else "1-INF-B"
                else:
                    group = "2-INF-A" if (idx <= 150 or (idx >= 181 and idx <= 210)) else "2-INF-B"

        batch_yr = 2026 if year == 1 else 2025
        dob_yr = 2005 if year == 1 else 2004

        u = User(institutional_id=inst_id, email=email, full_name=full_name, password_hash=password_hash, role_id=roles["STUDENT"].id, is_active=True, mfa_enabled=False, phone_enc=f"+421-901-23{idx:04d}")
        db.session.add(u)
        db.session.flush()
        users[inst_id] = u

        dept_lecs = [users[code].id for code, em, nm, d_c, dg, of in LECTURERS_DATA if depts_map.get(d_c, dept_kpi).id == assigned_prog.department_id]
        advisor_id = dept_lecs[idx % len(dept_lecs)] if dept_lecs else users["FAC101"].id

        sp = StudentProfile(
            user_id=u.id,
            roll_number=inst_id,
            program_id=assigned_prog.id,
            department_id=assigned_prog.department_id,
            batch_year=batch_yr,
            current_semester=sem_num,
            study_group=group,
            advisor_lecturer_id=advisor_id,
            academic_status="ACTIVE",
            dob_enc=f"{dob_yr}-05-15",
            address_enc="Letná 9, 042 00 Košice, Slovakia",
        )
        db.session.add(sp)
        db.session.flush()
        student_profiles[inst_id] = sp

        _seed_user_profile(u, is_student=True, roll=inst_id, user_num=idx, year=year)

    logger.info("  Seeded 240 Students across 11 degrees and 4 study stages with demographic profiles")

    # 9. Seed exactly 50 Constant Rooms across TUKE campus
    rooms_map = {}
    for r_code, r_num, abbr, name, bld, r_type, cap, eq in ROOMS_CONSTANT:
        fac_id = fei.id if bld in ["PK2", "PK6", "BN32"] else (sjf.id if bld == "L9" else ekf.id)
        dept_id = dept_kpi.id if bld in ["PK2", "PK6"] else (dept_kf.id if bld in ["N9", "BN32"] else dept_kram.id)
        r = Room(
            building=bld,
            room_code=r_code,
            room_number=r_num,
            abbreviation=abbr,
            name=name,
            room_type=r_type,
            capacity=cap,
            seating_capacity=cap,
            faculty_id=fac_id,
            department_id=dept_id,
            equipment_json=json.dumps(eq),
            facilities_json=json.dumps(eq),
            equipment_specs_json=json.dumps({item.lower(): True for item in eq}),
            is_active=True
        )
        db.session.add(r)
        db.session.flush()
        rooms_map[r_code] = r

    # Aliases for compatibility
    rooms_map["LH-101"] = rooms_map.get("PK2-101")
    rooms_map["LH-102"] = rooms_map.get("PK2-102")
    rooms_map["KPI-LAB-1"] = rooms_map.get("PK2-CL1")

    logger.info("  Seeded exactly 50 Constant Rooms across TUKE campus")

    # Setup Syllabi directory
    cfg_syllabi_dir = app.config.get("SYLLABI_DIR") if app is not None else None
    syllabi_dir = os.environ.get("SYLLABI_DIR") or cfg_syllabi_dir or "/app/data/syllabi"
    if not os.environ.get("SYLLABI_DIR") and not cfg_syllabi_dir and not os.path.exists("/app"):
        syllabi_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "syllabi"))
    os.makedirs(syllabi_dir, exist_ok=True)

    # 10. Seed 100 Courses across 11 Study Programs + Open Electives (all strictly 20 credits)
    courses_map = {}
    prog_code_map = {
        "BC-INF": bc_inf, "BC-CYB": bc_cyb, "BC-AI": bc_ai, "BC-CE": bc_ce, "BC-FBI": bc_fbi, "BC-ROB": bc_rob,
        "ING-IS": ing_is, "ING-SE": ing_se, "ING-DS": ing_ds, "ING-FM": ing_fm, "ING-ASM": ing_asm
    }
    all_rooms_list = list(rooms_map.values())

    for idx_c, (code, abbr, title, term, c_type, prereq_code, lang, yr, prog_code, is_compulsory) in enumerate(COURSES_DATA):
        if prog_code and prog_code in prog_code_map:
            c_prog = prog_code_map[prog_code]
            c_prog_id = c_prog.id
            c_dept_id = c_prog.department_id
        else:
            c_prog_id = None
            c_dept_id = dept_kf.id if (idx_c % 2 == 1) else dept_kpi.id

        assigned_room = all_rooms_list[idx_c % len(all_rooms_list)]
        r_num = assigned_room.room_number or assigned_room.room_code

        c = Course(
            department_id=c_dept_id,
            program_id=c_prog_id,
            code=code,
            abbreviation=abbr,
            title=title,
            credits=20,
            course_type=c_type,
            capacity=60,
            academic_year="2026/2027" if yr == 1 else "2027/2028",
            term=term,
            language=lang,
            syllabus_url=f"/api/academics/syllabi/{idx_c + 1}",
            is_archived=False,
            is_open_elective=(c_type == "OPEN_ELECTIVE"),
            is_compulsory=bool(is_compulsory),
            default_room_id=assigned_room.id,
            default_room_number=r_num,
        )
        db.session.add(c)
        db.session.flush()
        c.syllabus_url = f"/api/academics/syllabi/{c.id}"
        courses_map[code] = c

        dept_name = "Department of Computers and Informatics (KPI)"
        if c_dept_id == dept_kkui.id:
            dept_name = "Department of Cybernetics & AI (KKUI)"
        elif c_dept_id == dept_kemt.id:
            dept_name = "Department of Electronics & Telecom (KEMT)"
        elif c_dept_id == dept_kf.id:
            dept_name = "Department of Finance (KF)"
        elif c_dept_id == dept_kram.id:
            dept_name = "Department of Robotics & Mechatronics (KRaM)"

        generate_default_syllabus_pdf(c.code, c.title, c.credits, dept_name, os.path.join(syllabi_dir, f"course_{c.id}_{c.code}.pdf"))
        generate_default_syllabus_pdf(c.code, c.title, c.credits, dept_name, os.path.join(syllabi_dir, f"{c.code}_syllabus.pdf"))

    prereq_count = 0
    for item in COURSES_DATA:
        code = item[0]
        prereq_code = item[5]
        if prereq_code and prereq_code in courses_map:
            courses_map[code].prerequisite_course_id = courses_map[prereq_code].id
            prereq_count += 1
    db.session.flush()
    logger.info(f"  Seeded {len(COURSES_DATA)} Courses across 11 Study Programs (33 core, 47 elective, 20 open electives, all 20 credits, {prereq_count} prereq links)")

    # 11. Course Allocations (Assigning subjects to semesters & lecturers with primary room_id & room text)
    allocations_map = {}
    sem_map = {"WT": sem_2026_wt, "ST": sem_2027_st}
    lec_keys = [code for code, _, _, _, _, _ in LECTURERS_DATA]
    prog_course_indices = {}

    for idx, item in enumerate(COURSES_DATA):
        code, abbr, title, term, c_type, prereq_code, lang, yr, prog_code, is_compulsory = item
        target_sem = sem_map[term] if yr == 1 else (sem_2027_wt if term == "WT" else sem_2028_st)

        p_idx = 0
        if prog_code and prog_code in prog_code_map:
            p_list = list(prog_code_map.keys())
            p_idx = p_list.index(prog_code)
        else:
            p_idx = 11

        k = prog_course_indices.get(prog_code, 0)
        prog_course_indices[prog_code] = k + 1

        # Conflict-free lecturer and room assignment
        lec_id = users[lec_keys[(p_idx * 2 + k * 5) % len(lec_keys)]].id
        assigned_room = all_rooms_list[(p_idx * 4 + k) % len(all_rooms_list)]
        r_num = assigned_room.room_number or assigned_room.room_code
        alloc = CourseAllocation(
            course_id=courses_map[code].id,
            semester_id=target_sem.id,
            lecturer_id=lec_id,
            room_id=assigned_room.id,
            room=r_num,
            section="A"
        )
        db.session.add(alloc)
        db.session.flush()
        allocations_map[code] = alloc

    logger.info(f"  Allocated {len(allocations_map)} Courses across 4 semesters and 30 faculty lecturers with primary room_id")

    # 12. Timetable Slots: Collision-Free Scheduling for All Subjects & Lecturers
    alloc_net = allocations_map["23INF501"]
    alloc_os = allocations_map["23INF502"]
    alloc_prg = allocations_map["23INF103"]
    alloc_mat = allocations_map["23INF104"]
    alloc_dbs = allocations_map["23INF106"]
    alloc_cloud = allocations_map["23INF503"]
    alloc_oe110 = allocations_map["23OE110"]

    r1 = rooms_map["LH-101"]
    r2 = rooms_map["LH-102"]
    r3 = rooms_map["KPI-LAB-1"]

    # Baseline slots required by test suite
    slots = [
        TimetableSlot(allocation_id=alloc_net.id, room=r1.room_code, room_id=r1.id, day_of_week="MON", start_time="09:00", end_time="10:00", slot_type="LECTURE"),
        TimetableSlot(allocation_id=alloc_net.id, room=r1.room_code, room_id=r1.id, day_of_week="WED", start_time="10:00", end_time="11:00", slot_type="LECTURE"),
        TimetableSlot(allocation_id=alloc_os.id, room=r2.room_code, room_id=r2.id, day_of_week="TUE", start_time="09:00", end_time="10:00", slot_type="LECTURE"),
        TimetableSlot(allocation_id=alloc_os.id, room=r2.room_code, room_id=r2.id, day_of_week="THU", start_time="10:00", end_time="11:00", slot_type="LECTURE"),
        TimetableSlot(allocation_id=alloc_prg.id, room=r3.room_code, room_id=r3.id, day_of_week="FRI", start_time="11:00", end_time="13:00", slot_type="LAB"),
    ]

    occupied_rooms = [
        (r1.id, "MON", "09:00", "10:00"),
        (r1.id, "WED", "10:00", "11:00"),
        (r2.id, "TUE", "09:00", "10:00"),
        (r2.id, "THU", "10:00", "11:00"),
        (r3.id, "FRI", "11:00", "13:00"),
    ]
    occupied_lecturers = [
        (alloc_net.lecturer_id, "MON", "09:00", "10:00"),
        (alloc_net.lecturer_id, "WED", "10:00", "11:00"),
        (alloc_os.lecturer_id, "TUE", "09:00", "10:00"),
        (alloc_os.lecturer_id, "THU", "10:00", "11:00"),
        (alloc_prg.lecturer_id, "FRI", "11:00", "13:00"),
    ]
    alloc_slots_map = {
        alloc_net.id: [("MON", "09:00", "10:00"), ("WED", "10:00", "11:00")],
        alloc_os.id: [("TUE", "09:00", "10:00"), ("THU", "10:00", "11:00")],
        alloc_prg.id: [("FRI", "11:00", "13:00")],
    }

    def _overlaps(s1: str, e1: str, s2: str, e2: str) -> bool:
        return s1 < e2 and e1 > s2

    days = ["MON", "TUE", "WED", "THU", "FRI", "SAT"]
    all_rooms = list(rooms_map.values())

    # Pre-planned program schedule blocks: (day, start, end)
    bc_inf_sched = {
        "23INF104": [("MON", "13:30", "15:00")],
        "23INF106": [("WED", "13:30", "15:00")],
        "23INF107": [("TUE", "13:30", "15:00")],
        "23INF108": [("THU", "13:30", "15:00")],
        "23INF503": [("FRI", "14:00", "15:30")],
        "23INF112": [("MON", "15:15", "16:45")],
        "23INF113": [("WED", "15:15", "16:45")],
        "23INF114": [("TUE", "15:15", "16:45")],
    }

    # Other programs schedule templates: Core 0 (MON), Core 1 (TUE), Core 2 (FRI), Elective pairs (WED, THU)
    prog_sched_template = [
        ("MON", "08:00", "09:30"),  # Core 0
        ("TUE", "08:00", "09:30"),  # Core 1
        ("FRI", "08:00", "09:30"),  # Core 2
        ("WED", "08:00", "09:30"),  # Elec 0
        ("THU", "08:00", "09:30"),  # Elec 1
        ("WED", "11:30", "13:00"),  # Elec 2
        ("THU", "11:30", "13:00"),  # Elec 3
        ("WED", "13:30", "15:00"),  # Elec 4
        ("THU", "13:30", "15:00"),  # Elec 5
        ("SAT", "08:00", "09:30"),  # Elec 6
        ("SAT", "09:45", "11:15"),  # Elec 7
    ]

    other_programs = ["BC-CYB", "BC-AI", "BC-CE", "BC-FBI", "BC-ROB", "ING-IS", "ING-SE", "ING-DS", "ING-FM", "ING-ASM"]
    for p_idx, p_code in enumerate(other_programs):
        p_c_list = [c[0] for c in COURSES_DATA if c[8] == p_code]
        for c_idx, c_code in enumerate(p_c_list):
            if c_code not in bc_inf_sched:
                slot_timing = prog_sched_template[min(c_idx, len(prog_sched_template) - 1)]
                bc_inf_sched[c_code] = [slot_timing]

    # Open electives on Saturday & late afternoon
    open_elec_timings = [
        ("SAT", "08:00", "09:30"), ("SAT", "09:45", "11:15"), ("SAT", "11:30", "13:00"),
        ("SAT", "13:30", "15:00"), ("SAT", "15:15", "16:45"), ("SAT", "17:00", "18:30"),
        ("MON", "17:00", "18:30"), ("TUE", "17:00", "18:30"), ("WED", "17:00", "18:30"),
        ("THU", "17:00", "18:30"), ("FRI", "17:00", "18:30"),
    ]
    for oe_idx, c in enumerate([item[0] for item in COURSES_DATA if item[4] == "OPEN_ELECTIVE"]):
        t_slot = open_elec_timings[oe_idx % len(open_elec_timings)]
        bc_inf_sched[c] = [t_slot]

    fallback_candidates = [
        (d, st, et)
        for d in ["SAT", "MON", "TUE", "WED", "THU", "FRI"]
        for st, et in [
            ("15:15", "16:45"), ("17:00", "18:30"), ("13:30", "15:00"),
            ("11:30", "13:00"), ("08:00", "09:30"), ("09:45", "11:15"),
        ]
    ]

    # Schedule collision-free timetable slots for all courses
    for code, alloc in allocations_map.items():
        if code in ["23INF501", "23INF502", "23INF103"]:
            continue

        c = courses_map[code]
        stype = "LAB" if "LAB" in code or "CL" in (alloc.room or "") else "LECTURE"
        planned_slots = bc_inf_sched.get(code, [("SAT", "11:30", "13:00")])

        for (d, s_time, e_time) in planned_slots:
            # Check lecturer collision
            lec_busy = any(
                l_id == alloc.lecturer_id and ld == d and _overlaps(s_time, e_time, ls, le)
                for l_id, ld, ls, le in occupied_lecturers
            )
            if lec_busy:
                for cand_d, cand_s, cand_e in fallback_candidates:
                    if not any(
                        l_id == alloc.lecturer_id and ld == cand_d and _overlaps(cand_s, cand_e, ls, le)
                        for l_id, ld, ls, le in occupied_lecturers
                    ):
                        d, s_time, e_time = cand_d, cand_s, cand_e
                        break

            # Find free room (prefer alloc.room_id)
            target_room = None
            pref_room = next((r for r in all_rooms if r.id == alloc.room_id), None)
            if pref_room and not any(r_id == pref_room.id and rd == d and _overlaps(s_time, e_time, rs, re) for r_id, rd, rs, re in occupied_rooms):
                target_room = pref_room
            else:
                for r_obj in all_rooms:
                    if not any(r_id == r_obj.id and rd == d and _overlaps(s_time, e_time, rs, re) for r_id, rd, rs, re in occupied_rooms):
                        target_room = r_obj
                        break

            if not target_room:
                target_room = all_rooms[0]

            r_code = target_room.room_number or target_room.room_code
            slots.append(TimetableSlot(
                allocation_id=alloc.id,
                room=r_code,
                room_id=target_room.id,
                day_of_week=d,
                start_time=s_time,
                end_time=e_time,
                slot_type=stype,
            ))
            occupied_rooms.append((target_room.id, d, s_time, e_time))
            occupied_lecturers.append((alloc.lecturer_id, d, s_time, e_time))
            alloc_slots_map.setdefault(alloc.id, []).append((d, s_time, e_time))

    db.session.add_all(slots)
    db.session.flush()
    logger.info(f"  Seeded {len(slots)} collision-free Timetable Slots across 50 campus rooms")

    # 13. Enrollments across all 4 stages of study (3 Compulsory Core + 2 Selectable WT Electives = 5 active-semester courses)
    stu_martin = student_profiles["23INF001"]
    stu_elena = student_profiles["23INF002"]

    # Martin and Elena enrolled in 3 compulsory core + 2 active-WT selectable electives (+ 2 upcoming ST electives)
    db.session.add_all([
        Enrollment(student_id=stu_martin.id, allocation_id=alloc_net.id, status="ENROLLED"),
        Enrollment(student_id=stu_martin.id, allocation_id=alloc_os.id, status="ENROLLED"),
        Enrollment(student_id=stu_martin.id, allocation_id=alloc_prg.id, status="ENROLLED"),
        Enrollment(student_id=stu_martin.id, allocation_id=alloc_mat.id, status="ENROLLED"),
        Enrollment(student_id=stu_martin.id, allocation_id=alloc_dbs.id, status="ENROLLED"),
        Enrollment(student_id=stu_martin.id, allocation_id=alloc_cloud.id, status="ENROLLED"),
        Enrollment(student_id=stu_martin.id, allocation_id=alloc_oe110.id, status="ENROLLED"),

        Enrollment(student_id=stu_elena.id, allocation_id=alloc_net.id, status="ENROLLED"),
        Enrollment(student_id=stu_elena.id, allocation_id=alloc_os.id, status="ENROLLED"),
        Enrollment(student_id=stu_elena.id, allocation_id=alloc_prg.id, status="ENROLLED"),
        Enrollment(student_id=stu_elena.id, allocation_id=alloc_mat.id, status="ENROLLED"),
        Enrollment(student_id=stu_elena.id, allocation_id=alloc_dbs.id, status="ENROLLED"),
        Enrollment(student_id=stu_elena.id, allocation_id=alloc_cloud.id, status="ENROLLED"),
        Enrollment(student_id=stu_elena.id, allocation_id=alloc_oe110.id, status="ENROLLED"),
    ])

    def _allocs_conflict(alloc_id_list, cand_alloc_id) -> bool:
        cand_slots = alloc_slots_map.get(cand_alloc_id, [])
        for aid in alloc_id_list:
            for d1, s1, e1 in alloc_slots_map.get(aid, []):
                for d2, s2, e2 in cand_slots:
                    if d1 == d2 and _overlaps(s1, e1, s2, e2):
                        return True
        return False

    # Precompute WT core + WT electives per program (supplemented with Year-1 WT Open Electives)
    wt_open_electives = [courses_map[item[0]] for item in COURSES_DATA if item[4] == "OPEN_ELECTIVE" and item[3] == "WT" and item[7] == 1]
    program_cores = {}
    program_wt_electives = {}
    for p in all_programs:
        program_cores[p.code] = [courses_map[item[0]] for item in COURSES_DATA if item[8] == p.code and item[9]][:3]
        prog_wt_elecs = [courses_map[item[0]] for item in COURSES_DATA if item[8] == p.code and not item[9] and item[3] == "WT"]
        program_wt_electives[p.code] = prog_wt_elecs + wt_open_electives

    bc_inf_wt_pairs = [
        ("23INF104", "23INF106"),
        ("23INF107", "23INF108"),
        ("23INF104", "23INF107"),
        ("23INF106", "23INF108"),
    ]

    for idx in range(3, 241):
        s = student_profiles[f"23INF{idx:03d}"]
        p_code = s.program.code if s.program else "BC-INF"
        cores = program_cores.get(p_code, program_cores["BC-INF"])
        chosen_alloc_ids = [allocations_map[c.code].id for c in cores]

        if p_code == "BC-INF":
            pair = bc_inf_wt_pairs[idx % len(bc_inf_wt_pairs)]
            elec_allocs = [allocations_map[pair[0]], allocations_map[pair[1]]]
        else:
            elecs = program_wt_electives.get(p_code, program_wt_electives["BC-INF"])
            elec_allocs = []
            for ec in elecs:
                ea = allocations_map[ec.code]
                if ea.id not in chosen_alloc_ids and not _allocs_conflict(chosen_alloc_ids, ea.id):
                    elec_allocs.append(ea)
                    chosen_alloc_ids.append(ea.id)
                    if len(elec_allocs) == 2:
                        break

        enroll_list = [
            Enrollment(student_id=s.id, allocation_id=allocations_map[c.code].id, status="ENROLLED")
            for c in cores
        ] + [
            Enrollment(student_id=s.id, allocation_id=ea.id, status="ENROLLED")
            for ea in elec_allocs
        ]
        db.session.add_all(enroll_list)

    db.session.flush()
    logger.info("  Enrolled 240 students across all 11 programs: 3 compulsory core + 2 non-overlapping WT electives in active semester")

    # 14. Attendance Records
    base_date = date(2026, 10, 1)
    martin_statuses = ["PRESENT", "PRESENT", "PRESENT", "PRESENT", "ABSENT", "PRESENT", "PRESENT", "PRESENT", "PRESENT", "PRESENT"]
    elena_statuses  = ["PRESENT", "ABSENT",  "PRESENT", "ABSENT",  "ABSENT", "PRESENT", "PRESENT", "ABSENT",  "PRESENT", "PRESENT"]
    for i in range(10):
        s_date = base_date + timedelta(days=i * 2)
        db.session.add(AttendanceRecord(allocation_id=alloc_net.id, student_id=stu_martin.id, session_date=s_date, hour_slot=1, status=martin_statuses[i], marked_by=users["FAC101"].id))
        db.session.add(AttendanceRecord(allocation_id=alloc_net.id, student_id=stu_elena.id, session_date=s_date, hour_slot=1, status=elena_statuses[i], marked_by=users["FAC101"].id))
    db.session.flush()

    # 15. Assessments & Marks
    pub_time = datetime.utcnow()
    comp_cia1 = AssessmentComponent(allocation_id=alloc_net.id, title="Midterm Assessment 1", component_type="INTERNAL", max_score=50.0, weight_percent=20.0)
    comp_cia2 = AssessmentComponent(allocation_id=alloc_net.id, title="Midterm Assessment 2", component_type="INTERNAL", max_score=50.0, weight_percent=20.0)
    comp_model = AssessmentComponent(allocation_id=alloc_net.id, title="Final Exam", component_type="INTERNAL", max_score=100.0, weight_percent=60.0)
    db.session.add_all([comp_cia1, comp_cia2, comp_model])
    db.session.flush()

    db.session.add_all([
        StudentMark(component_id=comp_cia1.id, student_id=stu_martin.id, raw_score=44.0, state="PUBLISHED", entered_by=users["FAC101"].id, locked_at=pub_time),
        StudentMark(component_id=comp_cia2.id, student_id=stu_martin.id, raw_score=46.0, state="PUBLISHED", entered_by=users["FAC101"].id, locked_at=pub_time),
        StudentMark(component_id=comp_model.id, student_id=stu_martin.id, raw_score=88.0, state="PUBLISHED", entered_by=users["FAC101"].id, locked_at=pub_time),
        StudentMark(component_id=comp_cia1.id, student_id=stu_elena.id, raw_score=32.0, state="PUBLISHED", entered_by=users["FAC101"].id, locked_at=pub_time),
        StudentMark(component_id=comp_cia2.id, student_id=stu_elena.id, raw_score=30.0, state="PUBLISHED", entered_by=users["FAC101"].id, locked_at=pub_time),
        StudentMark(component_id=comp_model.id, student_id=stu_elena.id, raw_score=62.0, state="PUBLISHED", entered_by=users["FAC101"].id, locked_at=pub_time),
    ])
    db.session.flush()

    # 16. Semester Results across stages (all officially published)
    ao_uid = users["AO001"].id
    db.session.add_all([
        SemesterResult(student_id=stu_martin.id, semester_id=sem_2026_wt.id, sgpa=8.75, cgpa=8.60, total_credits_earned=40, result_status="PASS", is_published=True, published_by=ao_uid, published_at=pub_time),
        SemesterResult(student_id=stu_elena.id, semester_id=sem_2026_wt.id, sgpa=7.10, cgpa=7.25, total_credits_earned=40, result_status="PASS", is_published=True, published_by=ao_uid, published_at=pub_time),
    ])
    # Add historical completed semester results for Stage 2, 3, 4 students
    for idx in range(61, 71):
        s = student_profiles[f"23INF{idx:03d}"]
        db.session.add(SemesterResult(student_id=s.id, semester_id=sem_2026_wt.id, sgpa=7.80, cgpa=7.80, total_credits_earned=40, result_status="PASS", is_published=True, published_by=ao_uid, published_at=pub_time))
    for idx in range(121, 131):
        s = student_profiles[f"23INF{idx:03d}"]
        db.session.add(SemesterResult(student_id=s.id, semester_id=sem_2026_wt.id, sgpa=8.10, cgpa=8.10, total_credits_earned=40, result_status="PASS", is_published=True, published_by=ao_uid, published_at=pub_time))
        db.session.add(SemesterResult(student_id=s.id, semester_id=sem_2027_st.id, sgpa=8.25, cgpa=8.18, total_credits_earned=40, result_status="PASS", is_published=True, published_by=ao_uid, published_at=pub_time))
    for idx in range(181, 191):
        s = student_profiles[f"23INF{idx:03d}"]
        db.session.add(SemesterResult(student_id=s.id, semester_id=sem_2026_wt.id, sgpa=8.40, cgpa=8.40, total_credits_earned=40, result_status="PASS", is_published=True, published_by=ao_uid, published_at=pub_time))
        db.session.add(SemesterResult(student_id=s.id, semester_id=sem_2027_st.id, sgpa=8.50, cgpa=8.45, total_credits_earned=40, result_status="PASS", is_published=True, published_by=ao_uid, published_at=pub_time))
        db.session.add(SemesterResult(student_id=s.id, semester_id=sem_2027_wt.id, sgpa=8.65, cgpa=8.52, total_credits_earned=40, result_status="PASS", is_published=True, published_by=ao_uid, published_at=pub_time))
    db.session.flush()

    # 17. Fee Ledgers & Receipts
    martin_tuition = FeeLedger(student_id=stu_martin.id, semester_id=sem_2026_wt.id, fee_category="TUITION", amount_due=1500.0, amount_paid=1500.0, due_date=date(2026, 10, 31), status="PAID")
    martin_exam = FeeLedger(student_id=stu_martin.id, semester_id=sem_2026_wt.id, fee_category="EXAM", amount_due=100.0, amount_paid=100.0, due_date=date(2026, 11, 15), status="PAID")
    elena_tuition = FeeLedger(student_id=stu_elena.id, semester_id=sem_2026_wt.id, fee_category="TUITION", amount_due=1500.0, amount_paid=1500.0, due_date=date(2026, 10, 31), status="PAID")
    elena_exam = FeeLedger(student_id=stu_elena.id, semester_id=sem_2026_wt.id, fee_category="EXAM", amount_due=100.0, amount_paid=0.0, due_date=date(2026, 11, 15), status="UNPAID")
    db.session.add_all([martin_tuition, martin_exam, elena_tuition, elena_exam])
    db.session.flush()

    rcpt_1 = PaymentReceipt(receipt_number="RCPT-2026-001", ledger_id=martin_tuition.id, student_id=stu_martin.id, amount=1500.0, payment_method="NETBANKING", transaction_ref_enc="TB_PG_TXN_9876543210")
    rcpt_2 = PaymentReceipt(receipt_number="RCPT-2026-002", ledger_id=martin_exam.id, student_id=stu_martin.id, amount=100.0, payment_method="CARD", transaction_ref_enc="CARD_REF_112233445566")
    rcpt_3 = PaymentReceipt(receipt_number="RCPT-2026-003", ledger_id=elena_tuition.id, student_id=stu_elena.id, amount=1500.0, payment_method="CARD", transaction_ref_enc="SLSP_CC_7766554433")
    db.session.add_all([rcpt_1, rcpt_2, rcpt_3])
    db.session.flush()

    # 18. Notices & Settings
    db.session.add_all([
        Notice(department_id=None, author_id=users["ADM001"].id, title="Welcome to Academic Year 2026/2027 at TUKE", body="Classes commence from September 21, 2026 across Park Komenského and Letná campus. Timetables are now available."),
        Notice(department_id=dept_kpi.id, author_id=users["FAC101"].id, title="KPI Department: Laboratory Orientation", body="Computer Networks laboratory sessions will be held in PK2-201 and PK6-201."),
    ])
    for s_key, s_val, s_sec in [
        ("INSTITUTION_NAME", "Technical University of Košice (TUKE)", False),
        ("PAYMENT_GATEWAY_KEY", "tuke_pg_live_secret_key_prod_9921", True),
        ("AI_BOT_MODE", "FULL", False),
    ]:
        db.session.add(SystemSetting(key=s_key, value_enc=s_val, is_secret=s_sec, updated_by=users["ADM001"].id))
    db.session.flush()

    # 19. Extended Domains: Curriculum, Calendar, Materials, Holds, Quizzes
    db.session.add_all([
        CurriculumVersion(program_id=bc_inf.id, academic_year="2026/2027", category="CORE", min_credits=140, required_course_codes_json='["23INF501","23INF502","23INF103"]'),
        CurriculumVersion(program_id=bc_inf.id, academic_year="2026/2027", category="ELECTIVE", min_credits=40, required_course_codes_json='["23INF503","23INF104"]'),
        CurriculumVersion(program_id=bc_inf.id, academic_year="2026/2027", category="THESIS", min_credits=20, required_course_codes_json='["23INF112","23INF113"]'),
    ])

    db.session.add_all([
        AcademicCalendarEvent(semester_id=sem_2026_wt.id, title="Course Enrollment Window", event_type="REGISTRATION", start_date=date(2026, 6, 15), end_date=date(2026, 7, 15), description="Course registration and study plan enrollment."),
        AcademicCalendarEvent(semester_id=sem_2026_wt.id, title="WT Examination Period (Jan/Feb)", event_type="EXAM_PERIOD", start_date=date(2027, 1, 2), end_date=date(2027, 2, 28), description="Fixed Winter Term examination months."),
    ])

    # Moodle LMS Learning Materials for Week 1 to 12
    m1 = LearningMaterial(allocation_id=alloc_net.id, week_number=1, topic="Network Architectures & OSI Model", title="Lecture 1: OSI Reference Model & TCP/IP Stack", file_url="/materials/net_week1_slides.pdf", material_type="SLIDES", version=1, release_at=datetime(2026, 9, 15, 8, 0))
    m2 = LearningMaterial(allocation_id=alloc_net.id, week_number=2, topic="Application Layer Protocols", title="Lab 1 Sheet: Socket Programming in C", file_url="/materials/net_lab1_sockets.pdf", material_type="LAB_SHEET", version=1, release_at=datetime(2026, 9, 22, 8, 0))
    m3 = LearningMaterial(allocation_id=alloc_net.id, week_number=3, topic="Transport Layer: TCP vs UDP", title="Recorded Session: TCP Flow & Congestion Control", file_url="https://media.tuke.sk/net/tcp_lecture.mp4", material_type="RECORDED_LECTURE", version=1, release_at=datetime(2026, 9, 29, 8, 0))
    m4 = LearningMaterial(allocation_id=alloc_net.id, week_number=4, topic="Network Layer & Routing Algorithms", title="Reading List: Dijkstra & Distance Vector", file_url="https://kpi.fei.tuke.sk/net/routing_guide", material_type="EXTERNAL_LINK", version=1, release_at=datetime(2026, 10, 6, 8, 0))
    db.session.add_all([m1, m2, m3, m4])
    db.session.flush()

    # Track activity completion for Martin
    db.session.add(StudentMaterialCompletion(student_id=stu_martin.id, material_id=m1.id))

    # Assignments
    db.session.add(Assignment(
        allocation_id=alloc_net.id,
        title="Assignment 1: Multi-threaded HTTP Server in C",
        description="Implement a compliant HTTP/1.1 web server in C supporting concurrent client connections and static file serving.",
        max_score=100.0,
        weight_percent=15.0,
        hard_deadline=datetime(2026, 11, 30, 23, 59, 59),
        late_penalty_pct=10.0,
        rubric_json='{"functionality": 60, "code_quality": 20, "error_handling": 20}'
    ))

    # Quizzes
    db.session.add(Quiz(allocation_id=alloc_os.id, title="Quiz 1: Process Synchronization & Deadlocks", time_limit_minutes=25, passing_score=50.0, is_active=True))

    # Question Bank
    db.session.add_all([
        QuestionBankItem(course_id=courses_map["23INF501"].id, question_text="Which transport protocol provides reliable byte stream delivery?", question_type="MCQ", options_json='["UDP","TCP","ICMP","ARP"]', correct_answer="TCP", points=2.0),
        QuestionBankItem(course_id=courses_map["23INF501"].id, question_text="HTTP/2 uses binary framing instead of plain text.", question_type="TRUE_FALSE", options_json='["True","False"]', correct_answer="True", points=1.0),
    ])

    # Exam Schedules & Slots (Scheduled in fixed WT Exam Month: January)
    sched_net = ExamSchedule(allocation_id=alloc_net.id, exam_date=date(2027, 1, 20), start_time="09:00", end_time="11:00", room=r1.room_code, room_id=r1.id, exam_type="END_SEMESTER")
    db.session.add(sched_net)
    db.session.flush()

    eslot = ExamSlot(schedule_id=sched_net.id, room_id=r1.id, invigilator_id=users["FAC101"].id, exam_date=date(2027, 1, 20), start_time="09:00", end_time="11:00", seat_capacity=60, is_resit=False)
    db.session.add(eslot)
    db.session.flush()
    db.session.add(ExamRegistration(slot_id=eslot.id, student_id=stu_martin.id, status="REGISTERED"))

    # Student Holds: Elena has an active library hold
    db.session.add(StudentHold(student_id=stu_elena.id, hold_type="LIBRARY", reason="Unreturned University Library book: Computer Networks (5th ed, Tanenbaum)", placed_by=users["ADM001"].id, placed_at=datetime(2026, 9, 30), is_active=True))

    # Office Hours
    db.session.add(OfficeHourSlot(lecturer_id=users["FAC101"].id, day_of_week="WED", start_time="14:00", end_time="16:00", location="KPI-302", capacity=5, is_active=True))

    # 20. Genesis Tamper-Evident Audit Block
    prev_hash = "GENESIS"
    genesis_payload = "GENESIS|SYSTEM_BOOTSTRAP|SYSTEM|MAIS-ROOT|127.0.0.1"
    entry_hash = hashlib.sha256(genesis_payload.encode("utf-8")).hexdigest()

    genesis_log = AuditLog(
        action_type="SYSTEM_BOOTSTRAP",
        target_entity="SYSTEM",
        target_entity_id="MAIS-ROOT",
        actor_user_id=None,
        timestamp=datetime.utcnow(),
        source_ip="127.0.0.1",
        after_state=json.dumps({
            "status": "INITIALIZED",
            "schema_version": "2.0.0",
            "institution": "TUKE",
            "rooms_count": 50,
            "lecturers_count": 30,
            "students_count": 240,
            "courses_count": len(COURSES_DATA),
            "programs_count": 11,
            "timetable_slots_count": len(slots),
        }),
        reason="Institutional system bootstrapping and scaled 4-stage academic timetable dataset seed",
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )
    db.session.add(genesis_log)

    db.session.commit()
    logger.info("[seeder] TUKE institutional seed successfully committed to database!")


if __name__ == "__main__":
    from app import create_app
    app = create_app()
    with app.app_context():
        import sys
        force_flag = "--force" in sys.argv
        seed_database(app, force=force_flag)
