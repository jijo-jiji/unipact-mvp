"""UniPact's document style: every PDF (quotation, invoice, receipt, letters, agreements...) is built from
these pieces, so they all match the company templates ("Sales & Finance" and "Agreement & Letter").

Text passed in is plain text: it is escaped here, so a client's name or a project title can't break a page.
"""
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import CondPageBreak, HRFlowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

CENT = Decimal('0.01')
LOGO = Path(__file__).resolve().parent / 'assets' / 'unipact-logo.png'

NAVY = colors.HexColor('#0B1E63')
CYAN = colors.HexColor('#0090C6')
TEXT = colors.HexColor('#222222')
MUTED = colors.HexColor('#5B6478')
TINT = colors.HexColor('#E8F4FD')
BORDER = colors.HexColor('#C9D3E0')

MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 54, 45, 58
WIDTH = A4[0] - 2 * MARGIN_X

BODY = ParagraphStyle('body', fontName='Helvetica', fontSize=9, leading=12.5, textColor=TEXT)
BOLD = ParagraphStyle('bold', parent=BODY, fontName='Helvetica-Bold')
RIGHT = ParagraphStyle('right', parent=BODY, alignment=TA_RIGHT)
SOFT = ParagraphStyle('soft', parent=BODY, textColor=MUTED)
SOFT_RIGHT = ParagraphStyle('soft-right', parent=SOFT, alignment=TA_RIGHT)
SMALL = ParagraphStyle('small', parent=SOFT, fontSize=8, leading=10.5)
NAME = ParagraphStyle('name', parent=BOLD, textColor=NAVY)
LABEL = ParagraphStyle('label', parent=BOLD, fontSize=8, leading=11, textColor=CYAN)
TITLE = ParagraphStyle('title', parent=BOLD, fontSize=20, leading=23, textColor=NAVY, alignment=TA_RIGHT)
META = ParagraphStyle('meta', parent=SOFT, fontSize=8.5, leading=11.5, alignment=TA_RIGHT)
HEADING = ParagraphStyle('heading', parent=NAME, fontSize=11, leading=14)
HEAD = ParagraphStyle('head', parent=BOLD, fontSize=7.5, leading=9.5, textColor=colors.white)
HEAD_RIGHT = ParagraphStyle('head-right', parent=HEAD, alignment=TA_RIGHT)
TOTAL = ParagraphStyle('total', parent=BOLD, fontSize=10.5, leading=13, textColor=NAVY, alignment=TA_RIGHT)
BIG = ParagraphStyle('big', parent=NAME, fontSize=14, leading=18)
CLAUSE = ParagraphStyle('clause', parent=BODY, spaceAfter=4)
SMALL_CELL = ParagraphStyle('small-cell', parent=BODY, fontSize=8, leading=10.5)
SMALL_RIGHT = ParagraphStyle('small-right', parent=SMALL_CELL, alignment=TA_RIGHT)
BULLET = ParagraphStyle('bullet', parent=BODY, leftIndent=20, bulletIndent=7, spaceAfter=2)
CELL_BULLET = ParagraphStyle('cell-bullet', parent=BODY, fontSize=8.5, leading=11.5, leftIndent=20, bulletIndent=8)

FLUSH = [('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0),
         ('TOPPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 0), ('VALIGN', (0, 0), (-1, -1), 'TOP')]


# --- text ------------------------------------------------------------------

def p(text, style=BODY):
    return Paragraph(escape(str(text)).replace('\n', '<br/>'), style)


def pair(label, value, style=BODY):
    """"Label: value" with the value in bold."""
    return Paragraph(f"{escape(label)}: <b>{escape(str(value))}</b>", style)


def lines_of(text):
    """The non-empty lines of a text box, without any bullet the person typed themselves."""
    return [line for line in (raw.strip().lstrip('•-*').strip() for raw in str(text or '').splitlines()) if line]


def bullets(items, style=BULLET):
    return [Paragraph(escape(str(item)), style, bulletText='•') for item in items]


def amount(value):
    """1234.5 -> 1,234.50 (the column or label says RM)."""
    value = Decimal(value).quantize(CENT)
    return f"({-value:,.2f})" if value < 0 else f"{value:,.2f}"


def quantity(value):
    return f"{Decimal(value).normalize():f}"


def long_date(value):
    """12 December 2026, from a date, a datetime or an ISO string ('' when there is none)."""
    if not value:
        return ''
    if isinstance(value, str):
        value = date.fromisoformat(value)
    if isinstance(value, datetime):
        value = timezone.localtime(value)
    return f"{value.day} {value:%B %Y}"


def short_date(value):
    """12 Dec 2026, for narrow table columns."""
    return f"{date.fromisoformat(value):%d %b %Y}"


# --- blocks ----------------------------------------------------------------

def issuer_lines(contact=False):
    """UniPact's registration number, address and website, as printed on every document."""
    from .issuer import details as issuer_details

    details, contacts = issuer_details(), ['unipact.my']
    if contact:
        contacts += [c for c in (details['contact_email'], details['contact_phone']) if c]
    return [f"Reg. No. {settings.INVOICE_ISSUER_REGISTRATION_NO}", details['company_address'], ' · '.join(contacts)]


def header(title, meta):
    """Logo and business details on the left; the document's name, number and dates on the right."""
    left = [Image(str(LOGO), width=44, height=44, hAlign='LEFT'), Spacer(1, 4),
            p(settings.INVOICE_ISSUER_NAME, ParagraphStyle('issuer', parent=NAME, fontSize=9.5, leading=13)),
            *[p(line, SMALL) for line in issuer_lines(contact=True)]]
    right = [p(title, TITLE), Spacer(1, 5), *[pair(label, value, META) for label, value in meta if value]]
    table = Table([[left, right]], colWidths=[WIDTH * 0.5, WIDTH * 0.5])
    table.setStyle(TableStyle(FLUSH))
    return [table, Spacer(1, 10), HRFlowable(width='100%', thickness=1.6, color=CYAN, spaceBefore=0, spaceAfter=0), Spacer(1, 12)]


def party(label, name, lines=()):
    return [p(label, LABEL), Spacer(1, 2), p(name or '-', NAME), *[p(line, SOFT) for line in lines if line]]


def unipact_party(label, short=False):
    return party(label, settings.INVOICE_ISSUER_NAME, issuer_lines()[:1] if short else issuer_lines())


def client_party(label, client, attention=True):
    """client: {name, registration line, address, attention} as plain text; whatever is missing is left out."""
    lines = [client.get('registration', ''), client.get('address', '')]
    if attention and client.get('attention'):
        lines.append(f"Attn: {client['attention']}")
    return party(label, client.get('name'), lines)


def side_by_side(left, right):
    table = Table([[left, right]], colWidths=[WIDTH / 2, WIDTH / 2])
    table.setStyle(TableStyle(FLUSH + [('RIGHTPADDING', (0, 0), (0, 0), 14)]))
    return [table, Spacer(1, 14)]


def project_line(title):
    return [pair('Project', title, HEADING), Spacer(1, 6)] if title else []


def section(label, needs=60):
    """A small blue heading, never left alone at the bottom of a page: it moves to the next one when less
    than `needs` points are left."""
    return [CondPageBreak(needs), Spacer(1, 8), p(label, LABEL), Spacer(1, 3)]


def grid(headings, rows, widths, right=()):
    """A table with a navy heading row. Cells may be text or ready-made flowables; `right` lists the
    columns holding money."""
    total = sum(widths)
    body = [[p(h, HEAD_RIGHT if i in right else HEAD) for i, h in enumerate(headings)]]
    for row in rows:
        body.append([cell if isinstance(cell, (list, Paragraph)) else p(cell, RIGHT if i in right else BODY)
                     for i, cell in enumerate(row)])
    table = Table(body, colWidths=[WIDTH * w / total for w in widths], repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), NAVY), ('GRID', (0, 0), (-1, -1), 0.6, BORDER),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('VALIGN', (0, 0), (-1, 0), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))
    return table


def items_table(items):
    """The priced lines: [{description, details, quantity, unit_price}]."""
    rows = []
    for i, item in enumerate(items, start=1):
        number, price = Decimal(item.get('quantity') or 1), Decimal(item['unit_price'])
        rows.append([str(i), [p(item['description'], BOLD), *bullets(lines_of(item.get('details')), CELL_BULLET)],
                     quantity(number), amount(price), amount((number * price).quantize(CENT))])
    return [grid(['NO.', 'DESCRIPTION', 'QTY', 'UNIT (RM)', 'AMOUNT (RM)'], rows, [600, 5246, 800, 1500, 1600], right=(3, 4))]


def items_total(items):
    return sum(((Decimal(i.get('quantity') or 1) * Decimal(i['unit_price'])).quantize(CENT) for i in items), Decimal('0'))


def totals(rows, strong=None):
    """Right-hand totals box: [(label, amount)]. `strong` is the label of the highlighted row."""
    body, styles = [], []
    for i, (label, value) in enumerate(rows):
        main = label == strong
        body.append([p(label, TOTAL if main else SOFT_RIGHT), p(amount(value), TOTAL if main else RIGHT)])
        if main:
            styles.append(('BACKGROUND', (0, i), (-1, i), TINT))
    table = Table(body, colWidths=[WIDTH * 2700 / 9746, WIDTH * 1600 / 9746], hAlign='RIGHT')
    table.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.6, BORDER), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                               ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
                               ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 6), *styles]))
    return [Spacer(1, 12), table]


def payment_block(bank_name, account_name, account_number):
    return [KeepTogether([
        Spacer(1, 10), p('PAYMENT', LABEL), Spacer(1, 3),
        p(f"Bank: {bank_name}"), p(f"Account name: {account_name}"),
        p(f"Account number: {account_number}", BOLD), Spacer(1, 3),
        p('Please quote the document number as the payment reference and send proof of payment after transfer. '
          'All prices are in Malaysian Ringgit (RM).', SOFT),
    ])]


def signature(label, name='', position='', organisation='', signed_on='', note='Signature', extra=('Stamp',)):
    """One signing box. `note` replaces the word under the line, e.g. when it was accepted online."""
    return [p(label, LABEL), Spacer(1, 34), HRFlowable(width='94%', thickness=0.8, color=NAVY, hAlign='LEFT', spaceBefore=0, spaceAfter=2),
            p(note, SMALL), p(f"Name: {name}"), p(f"Position: {position}"),
            *([p(f"For: {organisation}")] if organisation is not None else []),
            *([p(f"Date: {signed_on}")] if signed_on is not None else []), *[p(f"{line}:") for line in extra]]


def signatures(*boxes):
    """One or two signing boxes, kept whole on one page."""
    cells = list(boxes) if len(boxes) > 1 else [boxes[0], '']
    table = Table([cells], colWidths=[WIDTH / 2, WIDTH / 2])
    table.setStyle(TableStyle(FLUSH))
    return [KeepTogether([Spacer(1, 16), table])]


def build(title, story, stamp=''):
    """The finished PDF as bytes, with UniPact's footer on every page. `stamp` is printed large across
    the pages of something that must not be used, e.g. DRAFT or CANCELLED."""
    def footer(canvas, _doc):
        canvas.saveState()
        if stamp:
            canvas.saveState()
            canvas.setFont('Helvetica-Bold', 84)
            canvas.setFillColor(MUTED, alpha=0.13)
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(45)
            canvas.drawCentredString(0, -20, stamp)
            canvas.restoreState()
        canvas.setFont('Helvetica', 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawCentredString(A4[0] / 2, 34, f"{settings.INVOICE_ISSUER_NAME} · {settings.INVOICE_ISSUER_REGISTRATION_NO} · unipact.my")
        if canvas.getPageNumber() > 1:
            canvas.drawRightString(A4[0] - MARGIN_X, 34, f"Page {canvas.getPageNumber()}")
        canvas.restoreState()

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=MARGIN_X - 6, rightMargin=MARGIN_X - 6,  # the frame pads 6pt
                            topMargin=MARGIN_TOP - 6, bottomMargin=MARGIN_BOTTOM - 6, title=title, author=settings.INVOICE_ISSUER_NAME)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


# --- amounts in words ------------------------------------------------------

_ONES = ['', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen',
         'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen']
_TENS = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety']


def _words(n):
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else '')
    for size, name in ((1_000_000, 'million'), (1000, 'thousand'), (100, 'hundred')):
        if n >= size:
            rest = n % size
            joiner = ' and ' if size == 100 or 0 < rest < 100 else ' '
            return f"{_words(n // size)} {name}" + (f"{joiner}{_words(rest)}" if rest else '')
    return ''


def ringgit_in_words(value):
    """1250.50 -> 'Ringgit Malaysia one thousand two hundred and fifty and sen fifty only'."""
    value = Decimal(value).quantize(CENT)
    ringgit, sen = int(value), int((value % 1) * 100)
    return f"Ringgit Malaysia {_words(ringgit) or 'zero'}" + (f" and sen {_words(sen)}" if sen else '') + ' only'
