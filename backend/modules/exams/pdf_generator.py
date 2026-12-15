"""
backend/modules/exams/pdf_generator.py
ReportLab PDF Generators for Hall Tickets and Official/Unofficial Grade Transcripts.
"""
from io import BytesIO
from datetime import datetime
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfgen import canvas


class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas for total page count and optional watermark."""
    def __init__(self, *args, **kwargs):
        self.watermark_text = kwargs.pop("watermark_text", None)
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_page_decorations(self, total_pages):
        self.saveState()
        # Optional diagonal watermark
        if self.watermark_text:
            self.setFont("Helvetica-Bold", 36)
            self.setFillColor(colors.Color(0.75, 0.75, 0.75, alpha=0.28))
            self.translate(300, 420)
            self.rotate(35)
            self.drawCentredString(0, 0, self.watermark_text)
            self.restoreState()
            self.saveState()

        # Footer page number
        self.setFont("Helvetica", 9)
        self.setFillColor(colors.HexColor("#555555"))
        page_str = f"Page {self._pageNumber} of {total_pages}"
        self.drawRightString(A4[0] - 36, 25, page_str)
        self.drawString(36, 25, "Modular Academic Information System (MAIS) — Technical University of Košice (TUKE)")
        self.restoreState()


def _get_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="InstHeader",
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=18,
        alignment=1,
        textColor=colors.HexColor("#0D233A"),
    ))
    styles.add(ParagraphStyle(
        name="InstSubHeader",
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        alignment=1,
        textColor=colors.HexColor("#444444"),
    ))
    styles.add(ParagraphStyle(
        name="DocTitle",
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        alignment=1,
        textColor=colors.HexColor("#1A365D"),
        spaceBefore=6,
        spaceAfter=10,
    ))
    styles.add(ParagraphStyle(
        name="SectionHeading",
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#0F2942"),
        spaceBefore=8,
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="MetaCellBold",
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=11,
        textColor=colors.HexColor("#1E293B"),
    ))
    styles.add(ParagraphStyle(
        name="MetaCellVal",
        fontName="Helvetica",
        fontSize=9,
        leading=11,
        textColor=colors.HexColor("#334155"),
    ))
    styles.add(ParagraphStyle(
        name="TableCell",
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#1E293B"),
    ))
    styles.add(ParagraphStyle(
        name="TableCellBold",
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#1E293B"),
    ))
    styles.add(ParagraphStyle(
        name="InstructionsText",
        fontName="Helvetica",
        fontSize=8,
        leading=10.5,
        textColor=colors.HexColor("#333333"),
    ))
    return styles


def generate_hall_ticket_pdf(student, semester, exam_schedules: list) -> bytes:
    """
    Renders an official autonomous examination hall ticket PDF.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=45,
    )
    styles = _get_styles()
    story = []

    # 1. Institutional Header
    story.append(Paragraph("TECHNICAL UNIVERSITY OF KOŠICE (TUKE)", styles["InstHeader"]))
    story.append(Paragraph("Faculty of Electrical Engineering and Informatics (FEI) & Faculty of Economics (EkF)", styles["InstSubHeader"]))
    story.append(Paragraph("Letná 9, 042 00 Košice, Slovak Republic | https://www.tuke.sk", styles["InstSubHeader"]))
    story.append(Spacer(1, 4))
    story.append(Paragraph(f"END SEMESTER EXAMINATION HALL TICKET — {semester.code if semester else 'CURRENT'}", styles["DocTitle"]))
    story.append(Spacer(1, 4))

    # 2. Student Metadata Table
    student_name = student.user.full_name if (student and student.user) else "N/A"
    program_name = student.program.name if (student and student.program) else "N/A"
    program_code = student.program.code if (student and student.program) else ""
    roll_no = student.roll_number if student else "N/A"
    sem_name = semester.code if semester else "N/A"

    meta_data = [
        [
            Paragraph("Roll Number:", styles["MetaCellBold"]),
            Paragraph(roll_no, styles["MetaCellVal"]),
            Paragraph("Semester:", styles["MetaCellBold"]),
            Paragraph(sem_name, styles["MetaCellVal"]),
        ],
        [
            Paragraph("Student Name:", styles["MetaCellBold"]),
            Paragraph(student_name, styles["MetaCellVal"]),
            Paragraph("Academic Year:", styles["MetaCellBold"]),
            Paragraph("2025–2026", styles["MetaCellVal"]),
        ],
        [
            Paragraph("Degree & Program:", styles["MetaCellBold"]),
            Paragraph(f"{program_name} ({program_code})", styles["MetaCellVal"]),
            Paragraph("Verification Code:", styles["MetaCellBold"]),
            Paragraph(f"HT-{sem_name}-{roll_no}", styles["MetaCellVal"]),
        ],
    ]
    t_meta = Table(meta_data, colWidths=[95, 175, 95, 155])
    t_meta.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#CBD5E1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t_meta)
    story.append(Spacer(1, 10))

    # 3. Exam Timetable Table
    story.append(Paragraph("SCHEDULED EXAMINATIONS", styles["SectionHeading"]))
    table_headers = [
        Paragraph("S.No", styles["TableCellBold"]),
        Paragraph("Course Code", styles["TableCellBold"]),
        Paragraph("Course Title", styles["TableCellBold"]),
        Paragraph("Date", styles["TableCellBold"]),
        Paragraph("Session / Time", styles["TableCellBold"]),
        Paragraph("Room", styles["TableCellBold"]),
        Paragraph("Type", styles["TableCellBold"]),
        Paragraph("Invigilator Sign", styles["TableCellBold"]),
    ]
    exam_rows = [table_headers]

    for idx, sched in enumerate(exam_schedules, 1):
        c_code = sched.get("course_code", "—")
        c_title = sched.get("course_title", "—")
        e_date = sched.get("exam_date", "—")
        e_time = f"{sched.get('start_time', '')}–{sched.get('end_time', '')}"
        raw_room = sched.get("room", "—")
        if isinstance(raw_room, dict):
            e_room = raw_room.get("room_number") or raw_room.get("name") or raw_room.get("room_code") or str(raw_room.get("id"))
        else:
            e_room = str(raw_room or "—")
        e_type = sched.get("exam_type", "—")

        exam_rows.append([
            Paragraph(str(idx), styles["TableCell"]),
            Paragraph(c_code, styles["TableCellBold"]),
            Paragraph(c_title, styles["TableCell"]),
            Paragraph(e_date, styles["TableCell"]),
            Paragraph(e_time, styles["TableCell"]),
            Paragraph(e_room, styles["TableCell"]),
            Paragraph(e_type, styles["TableCell"]),
            Paragraph("", styles["TableCell"]),
        ])

    if len(exam_rows) == 1:
        exam_rows.append([
            Paragraph("—", styles["TableCell"]),
            Paragraph("No exam schedules announced yet.", styles["TableCell"]),
            Paragraph("", styles["TableCell"]),
            Paragraph("", styles["TableCell"]),
            Paragraph("", styles["TableCell"]),
            Paragraph("", styles["TableCell"]),
            Paragraph("", styles["TableCell"]),
            Paragraph("", styles["TableCell"]),
        ])

    t_exams = Table(exam_rows, colWidths=[28, 68, 140, 68, 80, 48, 48, 40])
    t_exams.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F2942")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#94A3B8")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t_exams)
    story.append(Spacer(1, 14))

    # 4. Instructions
    story.append(Paragraph("RULES & INSTRUCTIONS FOR CANDIDATES", styles["SectionHeading"]))
    instructions = [
        "1. Candidates must produce this Hall Ticket along with their College Identity Card for every session.",
        "2. Candidates must be seated in the examination hall at least 15 minutes before the scheduled commencement.",
        "3. Mobile phones, electronic watches, calculators (unless explicitly permitted), and study materials are strictly banned.",
        "4. Malpractice of any form will lead to immediate confiscation, debarment, and referral to the Disciplinary Committee.",
        "5. Hall Ticket is issued conditionally subject to fulfillment of mandatory 75% attendance and fee clearance.",
    ]
    for inst in instructions:
        story.append(Paragraph(inst, styles["InstructionsText"]))
        story.append(Spacer(1, 2))

    story.append(Spacer(1, 24))

    # 5. Signatures Block
    sig_data = [
        [
            Paragraph("____________________________<br/><b>Candidate's Signature</b>", styles["TableCell"]),
            Paragraph("____________________________<br/><b>Chief Superintendent</b>", styles["TableCell"]),
            Paragraph("<b>TUKE Examination Board / Study Office</b><br/>Technical University of Košice", styles["TableCellBold"]),
        ]
    ]
    t_sig = Table(sig_data, colWidths=[170, 170, 180])
    t_sig.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
    ]))
    story.append(KeepTogether([t_sig]))

    def make_canvas(*args, **kwargs):
        return NumberedCanvas(*args, **kwargs)

    doc.build(story, canvasmaker=make_canvas)
    return buffer.getvalue()


def generate_transcript_pdf(student, semester_results: list, course_grades: dict, official: bool = False) -> bytes:
    """
    Renders an autonomous Grade Transcript PDF.
    If official is False: watermarked 'UNOFFICIAL — FOR STUDENT REFERENCE ONLY'.
    If official is True: rendered as an Official Sealed Transcript.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=45,
    )
    styles = _get_styles()
    story = []

    # 1. Header
    story.append(Paragraph("TECHNICAL UNIVERSITY OF KOŠICE (TUKE)", styles["InstHeader"]))
    story.append(Paragraph("Faculty of Electrical Engineering and Informatics (FEI) & Faculty of Economics (EkF)", styles["InstSubHeader"]))
    story.append(Paragraph("Letná 9, 042 00 Košice, Slovak Republic | https://www.tuke.sk", styles["InstSubHeader"]))
    story.append(Spacer(1, 4))

    title_text = "OFFICIAL CONSOLIDATED GRADE TRANSCRIPT" if official else "STUDENT GRADE TRANSCRIPT (UNOFFICIAL)"
    story.append(Paragraph(title_text, styles["DocTitle"]))
    story.append(Spacer(1, 4))

    # 2. Student Metadata
    student_name = student.user.full_name if (student and student.user) else "N/A"
    program_name = student.program.name if (student and student.program) else "N/A"
    program_code = student.program.code if (student and student.program) else ""
    roll_no = student.roll_number if student else "N/A"
    batch_year = student.batch_year if student else "N/A"
    acad_status = student.academic_status if student else "ACTIVE"

    now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    ver_code = f"VER-TRANS-{roll_no}-{datetime.utcnow().strftime('%Y%m%d%H%M')}" if official else "STUDENT-COPY"

    meta_data = [
        [
            Paragraph("Student Name:", styles["MetaCellBold"]),
            Paragraph(student_name, styles["MetaCellVal"]),
            Paragraph("Roll Number:", styles["MetaCellBold"]),
            Paragraph(roll_no, styles["MetaCellVal"]),
        ],
        [
            Paragraph("Degree & Program:", styles["MetaCellBold"]),
            Paragraph(f"{program_name} ({program_code})", styles["MetaCellVal"]),
            Paragraph("Batch Year:", styles["MetaCellBold"]),
            Paragraph(str(batch_year), styles["MetaCellVal"]),
        ],
        [
            Paragraph("Academic Status:", styles["MetaCellBold"]),
            Paragraph(acad_status, styles["MetaCellVal"]),
            Paragraph("Security / Verification:", styles["MetaCellBold"]),
            Paragraph(ver_code, styles["MetaCellVal"]),
        ],
    ]
    t_meta = Table(meta_data, colWidths=[100, 170, 110, 140])
    t_meta.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#CBD5E1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t_meta)
    story.append(Spacer(1, 10))

    # 3. Semester-by-Semester Results Breakdown
    total_cum_credits = 0
    final_cgpa = semester_results[-1].get("cgpa", 0.0) if semester_results else 0.0

    for sem_res in semester_results:
        sem_code = sem_res.get("semester_code", f"Semester {sem_res.get('semester_id')}")
        sgpa = sem_res.get("sgpa", 0.0)
        credits_earned = sem_res.get("total_credits_earned", 0)
        status = sem_res.get("result_status", "PASS")
        total_cum_credits += credits_earned

        story.append(Paragraph(
            f"<b>{sem_code}</b> | SGPA: <b>{sgpa:.2f}</b> | Credits Earned: <b>{credits_earned}</b> | Result: <b>{status}</b>",
            styles["SectionHeading"]
        ))

        # Courses in this semester
        courses = course_grades.get(sem_res.get("semester_id"), [])
        course_headers = [
            Paragraph("Course Code", styles["TableCellBold"]),
            Paragraph("Course Title", styles["TableCellBold"]),
            Paragraph("Credits", styles["TableCellBold"]),
            Paragraph("Total Marks", styles["TableCellBold"]),
            Paragraph("Grade", styles["TableCellBold"]),
            Paragraph("Grade Point", styles["TableCellBold"]),
            Paragraph("Status", styles["TableCellBold"]),
        ]
        c_rows = [course_headers]

        for c in courses:
            c_rows.append([
                Paragraph(c.get("code", "—"), styles["TableCellBold"]),
                Paragraph(c.get("title", "—"), styles["TableCell"]),
                Paragraph(str(c.get("credits", 0)), styles["TableCell"]),
                Paragraph(f"{c.get('total_marks', 0.0):.1f}", styles["TableCell"]),
                Paragraph(c.get("grade", "RA"), styles["TableCellBold"]),
                Paragraph(str(c.get("grade_point", 0)), styles["TableCell"]),
                Paragraph(c.get("status", "PASS"), styles["TableCell"]),
            ])

        if len(c_rows) == 1:
            c_rows.append([
                Paragraph("—", styles["TableCell"]),
                Paragraph("No individual course mark entries recorded.", styles["TableCell"]),
                Paragraph("—", styles["TableCell"]),
                Paragraph("—", styles["TableCell"]),
                Paragraph("—", styles["TableCell"]),
                Paragraph("—", styles["TableCell"]),
                Paragraph("—", styles["TableCell"]),
            ])

        t_courses = Table(c_rows, colWidths=[75, 175, 45, 60, 50, 60, 55])
        t_courses.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#94A3B8")),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(t_courses)
        story.append(Spacer(1, 8))

    # 4. Cumulative Performance Summary
    story.append(Spacer(1, 6))
    summary_data = [
        [
            Paragraph("Cumulative GPA (CGPA):", styles["MetaCellBold"]),
            Paragraph(f"<b>{final_cgpa:.2f}</b> / 10.00", styles["TableCellBold"]),
            Paragraph("Total Credits Earned:", styles["MetaCellBold"]),
            Paragraph(str(total_cum_credits), styles["TableCellBold"]),
            Paragraph("Classification:", styles["MetaCellBold"]),
            Paragraph("First Class with Distinction" if final_cgpa >= 8.5 else ("First Class" if final_cgpa >= 6.5 else "Pass"), styles["TableCellBold"]),
        ]
    ]
    t_summary = Table(summary_data, colWidths=[120, 75, 105, 50, 75, 95])
    t_summary.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EFF6FF")),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#2563EB")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#BFDBFE")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t_summary)
    story.append(Spacer(1, 16))

    # 5. Grading Scale Reference
    story.append(Paragraph("ECTS 10-Point / Grade Scale: A [>=90, 10.0] | B [80-89, 9.0] | C [70-79, 8.0] | D [60-69, 7.0] | E [50-59, 6.0] | FX [<50, Failed / 0.0]", styles["InstructionsText"]))
    story.append(Spacer(1, 20))

    # 6. Official Seal / Signature
    if official:
        seal_text = "<b>[OFFICIAL SEAL — CONTROLLER OF EXAMINATIONS]</b><br/>Verified & Authenticated by COE Office"
    else:
        seal_text = "<i>[STUDENT REFERENCE COPY — NOT AN OFFICIAL TRANSCRIPT]</i>"

    sig_data = [
        [
            Paragraph(f"Issued On: {now_str}", styles["InstructionsText"]),
            Paragraph(seal_text, styles["TableCell"]),
            Paragraph("<b>Dr. C. Ramesh</b><br/>Controller of Examinations", styles["TableCellBold"]),
        ]
    ]
    t_sig = Table(sig_data, colWidths=[170, 180, 170])
    t_sig.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
    ]))
    story.append(KeepTogether([t_sig]))

    watermark_str = None if official else "UNOFFICIAL — FOR STUDENT REFERENCE ONLY"

    def make_canvas(*args, **kwargs):
        return NumberedCanvas(*args, watermark_text=watermark_str, **kwargs)

    doc.build(story, canvasmaker=make_canvas)
    return buffer.getvalue()
