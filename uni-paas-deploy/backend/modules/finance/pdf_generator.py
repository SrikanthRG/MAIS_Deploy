"""
backend/modules/finance/pdf_generator.py
ReportLab PDF Generator for Official Electronic Fee Payment Receipts.
"""
from io import BytesIO
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfgen import canvas
from core.crypto import mask_sensitive


class ReceiptNumberedCanvas(canvas.Canvas):
    """Two-pass canvas for footer page numbering and security border."""
    def __init__(self, *args, **kwargs):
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
        # Top and bottom institutional accent bars
        self.setFillColor(colors.HexColor("#0D233A"))
        self.rect(36, A4[1] - 20, A4[0] - 72, 4, fill=1, stroke=0)
        self.setFillColor(colors.HexColor("#0D233A"))
        self.rect(36, 28, A4[0] - 72, 2, fill=1, stroke=0)

        # Footer text
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#555555"))
        self.drawString(36, 16, "Technical University of Košice (TUKE) — Cryptographically Verified E-Receipt")
        page_str = f"Page {self._pageNumber} of {total_pages}"
        self.drawRightString(A4[0] - 36, 16, page_str)
        self.restoreState()


def _get_receipt_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReceiptInstHeader",
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        alignment=1,
        textColor=colors.HexColor("#0D233A"),
    ))
    styles.add(ParagraphStyle(
        name="ReceiptSubHeader",
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        alignment=1,
        textColor=colors.HexColor("#4A5568"),
    ))
    styles.add(ParagraphStyle(
        name="ReceiptTitle",
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        alignment=1,
        textColor=colors.HexColor("#1A365D"),
    ))
    styles.add(ParagraphStyle(
        name="ReceiptLabel",
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#2D3748"),
    ))
    styles.add(ParagraphStyle(
        name="ReceiptValue",
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#1A202C"),
    ))
    styles.add(ParagraphStyle(
        name="ReceiptTableHeader",
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        alignment=1,
        textColor=colors.white,
    ))
    styles.add(ParagraphStyle(
        name="ReceiptTableCell",
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        alignment=1,
        textColor=colors.HexColor("#1A202C"),
    ))
    styles.add(ParagraphStyle(
        name="ReceiptNotice",
        fontName="Helvetica-Oblique",
        fontSize=7.5,
        leading=10,
        alignment=1,
        textColor=colors.HexColor("#4A5568"),
    ))
    return styles


def generate_receipt_pdf(student, ledger, receipt) -> bytes:
    """
    Renders an official institutional fee receipt (Technical University of Košice (TUKE))
    with receipt number, student metadata, itemized breakdown, and masked transaction reference.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=36,
    )
    styles = _get_receipt_styles()
    story = []

    # 1. Header
    story.append(Paragraph("TECHNICAL UNIVERSITY OF KOŠICE (TUKE)", styles["ReceiptInstHeader"]))
    story.append(Paragraph(
        "Public University Established in 1952 | Letná 9, 042 00 Košice, Slovak Republic<br/>"
        "https://www.tuke.sk",
        styles["ReceiptSubHeader"]
    ))
    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#0D233A"), spaceAfter=8))
    story.append(Paragraph("OFFICIAL ELECTRONIC FEE PAYMENT RECEIPT", styles["ReceiptTitle"]))
    story.append(Spacer(1, 8))

    # 2. Receipt & Student Metadata Table
    student_name = student.user.full_name if (student and getattr(student, "user", None)) else "Student"
    roll_number = student.roll_number if student else "N/A"
    program_info = "N/A"
    if student and getattr(student, "program", None):
        program_info = f"{student.program.code} - {student.program.name}"
    semester_info = "N/A"
    if ledger and getattr(ledger, "semester", None):
        semester_info = ledger.semester.code
    elif student:
        semester_info = f"Semester {student.current_semester}"

    paid_date_str = receipt.paid_at.strftime("%Y-%m-%d %H:%M:%S UTC") if receipt.paid_at else datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")

    meta_data = [
        [
            Paragraph("Receipt Number:", styles["ReceiptLabel"]),
            Paragraph(f"<b>{receipt.receipt_number}</b>", styles["ReceiptValue"]),
            Paragraph("Payment Date:", styles["ReceiptLabel"]),
            Paragraph(paid_date_str, styles["ReceiptValue"]),
        ],
        [
            Paragraph("Student Name:", styles["ReceiptLabel"]),
            Paragraph(student_name, styles["ReceiptValue"]),
            Paragraph("Roll Number:", styles["ReceiptLabel"]),
            Paragraph(f"<b>{roll_number}</b>", styles["ReceiptValue"]),
        ],
        [
            Paragraph("Academic Program:", styles["ReceiptLabel"]),
            Paragraph(program_info, styles["ReceiptValue"]),
            Paragraph("Semester:", styles["ReceiptLabel"]),
            Paragraph(semester_info, styles["ReceiptValue"]),
        ],
    ]

    meta_table = Table(meta_data, colWidths=[90, 170, 90, 170])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E0")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 12))

    # 3. Itemized Fee Breakdown Table
    breakdown_header = [
        Paragraph("Fee Category", styles["ReceiptTableHeader"]),
        Paragraph("Total Due (EUR)", styles["ReceiptTableHeader"]),
        Paragraph("Paid in Txn (EUR)", styles["ReceiptTableHeader"]),
        Paragraph("Total Paid (EUR)", styles["ReceiptTableHeader"]),
        Paragraph("Balance (EUR)", styles["ReceiptTableHeader"]),
        Paragraph("Status", styles["ReceiptTableHeader"]),
    ]

    category = ledger.fee_category if ledger else "FEES"
    due_amt = f"€{ledger.amount_due:.2f}" if ledger else f"€{receipt.amount:.2f}"
    txn_amt = f"€{receipt.amount:.2f}"
    total_paid = f"€{ledger.amount_paid:.2f}" if ledger else f"€{receipt.amount:.2f}"
    balance = f"€{max(0.0, ledger.amount_due - ledger.amount_paid):.2f}" if ledger else "€0.00"
    status_str = ledger.status if ledger else "PAID"

    breakdown_row = [
        Paragraph(category, styles["ReceiptTableCell"]),
        Paragraph(due_amt, styles["ReceiptTableCell"]),
        Paragraph(txn_amt, styles["ReceiptTableCell"]),
        Paragraph(total_paid, styles["ReceiptTableCell"]),
        Paragraph(balance, styles["ReceiptTableCell"]),
        Paragraph(f"<b>{status_str}</b>", styles["ReceiptTableCell"]),
    ]

    breakdown_table = Table([breakdown_header, breakdown_row], colWidths=[100, 85, 85, 85, 85, 80])
    breakdown_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0D233A")),
        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E0")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(breakdown_table)
    story.append(Spacer(1, 12))

    # 4. Payment & Gateway Transaction Details
    masked_ref = mask_sensitive(receipt.transaction_ref_enc) if receipt.transaction_ref_enc else "N/A"
    payment_details_data = [
        [
            Paragraph("Payment Method:", styles["ReceiptLabel"]),
            Paragraph(receipt.payment_method or "ONLINE", styles["ReceiptValue"]),
            Paragraph("Transaction Status:", styles["ReceiptLabel"]),
            Paragraph("<b>COMPLETED (SUCCESS)</b>", styles["ReceiptValue"]),
        ],
        [
            Paragraph("Gateway Reference:", styles["ReceiptLabel"]),
            Paragraph(f"<code>{masked_ref}</code>", styles["ReceiptValue"]),
            Paragraph("Ledger Updated Status:", styles["ReceiptLabel"]),
            Paragraph(f"<b>{status_str}</b>", styles["ReceiptValue"]),
        ],
    ]
    pay_table = Table(payment_details_data, colWidths=[110, 150, 110, 150])
    pay_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F0FFF4")),
        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#68D391")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#C6F6D5")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(pay_table)
    story.append(Spacer(1, 16))

    # 5. Institutional Disclaimer & Seal Note
    notice_text = (
        "This is an authentic, system-generated electronic payment receipt issued by the TUKE Finance & Economic Office "
        "of Sri Ramakrishna College of Arts and Science. The transaction reference is cryptographically secured "
        "and logged in the immutable institutional ledger. No physical signature is required."
    )
    story.append(Table([
        [Paragraph(notice_text, styles["ReceiptNotice"])]
    ], colWidths=[520], style=[
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#A0AEC0")),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EDF2F7")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))

    def make_canvas(*args, **kwargs):
        return ReceiptNumberedCanvas(*args, **kwargs)

    doc.build(story, canvasmaker=make_canvas)
    return buffer.getvalue()
