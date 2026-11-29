"""The activity proposal paper, laid out like MIIT's "Template Proposal SAF 2026" (Deputy Dean's and Dean's
approval versions), filled from the proposal and the online sign-off.

`paper(activity)` returns the paper as plain data. The app shows it as a page preview (before sending and on the
activity page) and `render_pdf(activity)` prints the same data as an A4 PDF, so both always match:

    page 1  sector/budget box, secretariat approval box, logo, TO/FROM/DATE/SUBJECT,
            1 Introduction, 2 Background, 3 Objectives, remarks
    page 2  4 Program overview, 5 Justifications, 6 Financial implication, 7 Conclusion
    page 3  signature boxes (Prepared / Acknowledged, Supported / Reviewed, SRC budget / Verified),
            Head of Management & Finance endorsement
    page 4  Deputy Dean's approval (or recommendation, then the Dean's approval above RM 5,000)
"""
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.utils import timezone

from campaigns.workdays import MALAYSIA

from . import approvals
from .activities import chain_for, has_budget, money, needs_dean
from .models import ApprovalStep, OrgUnit, RoleAssignment
from .models import CampusRole as R

LOGO = Path(__file__).resolve().parent / 'assets' / 'unikl-miit-logo.png'

REMARKS = [
    "If the activity or program involves only one sector, Deputy Dean's approval from your sector is required.",
    'If the activity or program involves a combination of sectors or is cross-sector, approval from both Deputy '
    'Deans is required.',
    "If the budget for the activity or program is below RM5K, it requires the Deputy Dean's approval only.",
    "If the budget for the activity or program is above RM5K, it requires the Dean's approval.",
    "For an internal memo, only the Head of Management & Finance, Deputy Deans' or Dean's approval is required.",
]

# Signature boxes in the order they sit on the form, two to a row
GRID = [('Prepared by:', None), ('Acknowledged by:', R.SRC_EXCO),
        ('Supported by:', R.ADVISOR), ('Reviewed by:', R.SECTION_EXECUTIVE),
        ('SRC Budget Endorsement by:', R.SRC_PRESIDENT), ('Verified by:', R.HEAD_OF_SECTION)]


def _name(user):
    if not user:
        return ''
    for attr in ('staff_profile', 'student_profile'):
        profile = getattr(user, attr, None) if hasattr(user, attr) else None
        if profile and profile.full_name:
            return profile.full_name
    return user.get_full_name() or user.email


def _date(value):
    return f'{value.day} {value:%B %Y}' if value else ''


def _local(value):
    return timezone.localtime(value, MALAYSIA) if value else None


def _time(value):
    return value.strftime('%I:%M %p').lstrip('0')


class _Step:
    """A step of the chain, saved (with its decision) or not yet (for the preview before sending)."""

    def __init__(self, roles, scope, decision=ApprovalStep.Decision.PENDING, decided_by=None, decided_at=None,
                 comment='', assignee=None):
        self.roles, self.scope, self.decision = roles, scope, decision
        self.decided_by, self.decided_at, self.comment, self.assignee = decided_by, decided_at, comment, assignee


def _steps(activity):
    approval = getattr(activity, 'approval', None) if activity.pk else None
    if approval:
        return [_Step(s.roles, s.scope, s.decision, s.decided_by, s.decided_at, s.comment, s.assignee)
                for s in approval.steps.select_related('scope', 'decided_by', 'assignee').order_by('order')]
    return [_Step(s['roles'], s['scope'], assignee=s.get('assignee')) for s in chain_for(activity)]


def _holder(step):
    """Who signs (or signed) this step, with the assignment that lets them."""
    probe = ApprovalStep(roles=step.roles, scope=step.scope)
    person = step.decided_by or step.assignee
    if person is None:
        people = approvals.signers(probe)
        person = people[0] if len(people) == 1 else None
    if person is None:
        return None, None
    for assignment in RoleAssignment.objects.current().filter(user=person, role__in=step.roles) \
            .select_related('unit'):
        if approvals.assignment_fits(assignment, probe):
            return person, assignment
    return person, None


def _position(step, person, assignment, activity):
    role = assignment.role if assignment else step.roles[0]
    year = _local(activity.starts_at).year
    src = f'Student Representative Committee {year}'
    if role == R.SRC_EXCO:
        return (f'Exco {assignment.position}' if assignment and assignment.position else 'Exco'), src
    if role == R.SRC_PRESIDENT:
        return 'President', src
    if role in (R.ADVISOR, R.CO_ADVISOR):
        return ('Co-Advisor' if role == R.CO_ADVISOR else 'Advisor'), activity.club.name
    if role == R.SECTION_EXECUTIVE:
        title = getattr(getattr(person, 'staff_profile', None), 'title', '') if person else ''
        return title or 'Section Executive', activity.club.parent.name
    if role == R.HEAD_OF_SECTION:
        return 'Head of Section', activity.club.parent.name
    if role == R.HEAD_FINANCE:
        return 'Head of Management and Finance', 'UniKL MIIT'
    if role == R.DEPUTY_DEAN:
        return f'({step.scope.name})' if step.scope.kind == OrgUnit.Kind.OFFICE else '(Deputy Dean)', 'UniKL MIIT'
    if role == R.DEAN:
        return '(Dean / Head of Campus)', 'UniKL MIIT'
    return R(role).label if role in R.values else role, ''


def _state(step):
    if step is None:
        return 'not_required'
    return {ApprovalStep.Decision.APPROVED: 'signed', ApprovalStep.Decision.REJECTED: 'rejected',
            ApprovalStep.Decision.SKIPPED: 'not_required'}.get(step.decision, 'pending')


def _box(heading, step, activity):
    if step is None:
        return {'heading': heading, 'state': 'not_required', 'name': '', 'position': '', 'unit': '', 'date': '',
                'comment': ''}
    person, assignment = _holder(step)
    position, unit = _position(step, person, assignment, activity)
    return {'heading': heading, 'state': _state(step), 'name': _name(person).upper(), 'position': position,
            'unit': unit, 'date': _date(_local(step.decided_at)), 'comment': step.comment}


def _decision(heading, comment_heading, options, step, activity):
    box = _box(heading, step, activity)
    chosen = {'signed': 0, 'rejected': 1}.get(box['state'])
    return {**box, 'comment_heading': comment_heading, 'options': options, 'chosen': chosen,
            'name': _name(_holder(step)[0])}


def paper(activity):
    club, campus = activity.club, activity.club.campus
    dean = needs_dean(activity)
    steps = _steps(activity)
    by_role = {}
    for step in steps:
        for role in step.roles:
            by_role.setdefault(role, step)
    deputy = by_role.get(R.DEPUTY_DEAN)
    office = deputy.scope.short_name.replace('DD ', '') if deputy and deputy.scope.kind == OrgUnit.Kind.OFFICE else ''

    start, end = _local(activity.starts_at), _local(activity.ends_at)
    if start.date() == end.date():
        day = _date(start)
    elif (start.month, start.year) == (end.month, end.year):
        day = f'{start.day} – {_date(end)}'
    else:
        day = f'{_date(start)} – {_date(end)}'
    budget = has_budget(activity)

    creator = activity.created_by
    position = ''
    if creator:
        held = RoleAssignment.objects.current().filter(user=creator, unit=club, role=R.COMMITTEE).first()
        position = held.position if held and held.position else 'Committee'
    prepared = {'heading': 'Prepared by:', 'state': 'signed' if activity.pk else 'pending',
                'name': _name(creator).upper(), 'position': position, 'unit': club.name,
                'date': _date(_local(activity.created_at)) if activity.pk else '', 'comment': ''}
    boxes = [prepared] + [_box(heading, by_role.get(role), activity) for heading, role in GRID[1:]]

    decisions = []
    if R.HEAD_FINANCE in by_role:
        decisions.append(_decision('HEAD OF MANAGEMENT AND FINANCE ENDORSEMENT', 'RECOMMENDATION',
                                   ['Recommend', 'Not Recommend'], by_role[R.HEAD_FINANCE], activity))
    if deputy:
        decisions.append(_decision("DEPUTY DEAN'S RECOMMENDATION" if dean else "DEPUTY DEAN'S APPROVAL", 'COMMENTS',
                                   ['Recommend', 'Not Recommend'] if dean else ['Approved', 'Not Approved'],
                                   deputy, activity))
    if R.DEAN in by_role:
        decisions.append(_decision("DEAN'S APPROVAL", 'COMMENTS', ['Approved', 'Not Approved'], by_role[R.DEAN],
                                   activity))

    signed_offices = {s.scope.short_name for s in steps if R.DEPUTY_DEAN in s.roles and _state(s) == 'signed'}
    finance = by_role.get(R.HEAD_FINANCE)
    secretariat = [{'label': 'HOMF', 'ticked': bool(finance and _state(finance) == 'signed')}] + \
        [{'label': label, 'ticked': label in signed_offices} for label in ('DD A&T', 'DD SDCL', 'DD IIIP')]

    rows = []
    for i, row in enumerate(activity.budget_items or [], start=1):
        price, qty = Decimal(str(row.get('price') or 0)), Decimal(str(row.get('quantity') or 1))
        rows.append({'no': i, 'item': row.get('item') or '', 'price': money(price), 'quantity': f'{qty.normalize():f}',
                     'total': money(price * qty)})
    sources = [['Student Activity Fund', activity.funding_saf], ['UniKL MIIT', activity.funding_campus],
               ['Others', activity.funding_other]]
    extra = activity.extra or {}
    venue = f'{activity.venue}{"" if activity.on_campus else " (off campus)"}'
    return {
        'kind': 'dean' if dean else 'deputy_dean',
        'running_title': f'PROJECT PROPOSAL – {activity.title.upper()}',
        'matrix': {'sector': club.sector or '', 'with_saf': activity.with_saf, 'above_threshold': dean},
        'secretariat': secretariat,
        'approval_number': activity.approval_number,
        'heading': 'REQUEST FOR DEAN / HEAD OF CAMPUS APPROVAL' if dean else "REQUEST FOR DEPUTY DEAN'S APPROVAL",
        'memo': [['TO', 'DEAN / HEAD OF CAMPUS' if dean else f'DEPUTY DEAN ({office or "SDCL"})'],
                 ['FROM', club.name.upper()],
                 ['DATE', _date(_local(activity.created_at) if activity.pk else timezone.localtime(timezone=MALAYSIA)).upper()],
                 ['SUBJECT', f'PROPOSAL FOR {activity.title.upper()}']],
        'introduction': (f'This paper seeks the approval from the UniKL {campus.short_name or campus.name} Management '
                         f'{"to provide a budget " if budget else ""}for {activity.title}, which is to be held on '
                         f'{day} at {venue}.'),
        'background': activity.background,
        'objectives': list(activity.objectives or []),
        'overview': [['Name of Program', activity.title], ['Date', day],
                     ['Time', f'{_time(start)} – {_time(end)}'], ['Venue', venue]],
        'justification': activity.justification,
        'budget': {'rows': rows, 'total': money(activity.total_budget),
                   'sources': [[label, money(amount) if amount else '–'] for label, amount in sources]} if budget else None,
        'conclusion': extra.get('conclusion', ''),
        'person_in_charge': extra.get('person_in_charge', ''),
        'signatures': [boxes[i:i + 2] for i in range(0, 6, 2)],
        'decisions': decisions,
        'remarks': REMARKS,
    }


# --- PDF -----------------------------------------------------------------------------------------------------------

STATE_TEXT = {'signed': 'Signed online', 'pending': 'Awaiting signature', 'rejected': 'Not supported',
              'not_required': 'Not required for this proposal'}


def render_pdf(activity):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (CondPageBreak, Flowable, Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                    TableStyle)

    data = paper(activity)
    black, grey, red = colors.black, colors.HexColor('#EFEFEF'), colors.HexColor('#C00000')
    signed = colors.HexColor('#0F7B3E')
    body = ParagraphStyle('body', fontName='Helvetica', fontSize=10.5, leading=16, alignment=TA_JUSTIFY)
    plain = ParagraphStyle('plain', parent=body, alignment=0)
    bold = ParagraphStyle('bold', parent=plain, fontName='Helvetica-Bold')
    small = ParagraphStyle('small', parent=plain, fontSize=8, leading=10)
    tiny_c = ParagraphStyle('tinyc', parent=small, fontName='Helvetica-Bold', fontSize=6.5, leading=8,
                            alignment=TA_CENTER)
    cell = ParagraphStyle('cell', parent=plain, fontSize=9.5, leading=12)
    cell_c = ParagraphStyle('cellc', parent=cell, alignment=TA_CENTER)
    cell_b = ParagraphStyle('cellb', parent=cell, fontName='Helvetica-Bold', alignment=TA_CENTER)
    cell_r = ParagraphStyle('cellr', parent=cell, alignment=TA_RIGHT)
    heading = ParagraphStyle('heading', parent=bold, fontSize=11.5, alignment=TA_CENTER)
    section = ParagraphStyle('section', parent=bold, fontSize=11, spaceBefore=8, spaceAfter=4)
    indent = ParagraphStyle('indent', parent=body, leftIndent=7 * mm)

    def p(text, style=body):
        return Paragraph(escape(str(text if text not in (None, '') else '')).replace('\n', '<br/>'), style)

    width = A4[0] - 30 * mm

    class Tick(Flowable):
        """A drawn check mark, so it prints the same in every PDF viewer (no symbol font needed)."""

        def __init__(self, on=True, size=3.6 * mm):
            super().__init__()
            self.on, self.width, self.height = on, size, size

        def draw(self):
            if not self.on:
                return
            c, s = self.canv, self.width
            c.setStrokeColor(black)
            c.setLineWidth(1.3)
            c.setLineCap(1)
            path = c.beginPath()
            path.moveTo(s * 0.1, s * 0.5)
            path.lineTo(s * 0.4, s * 0.15)
            path.lineTo(s * 0.95, s * 0.9)
            c.drawPath(path, stroke=1, fill=0)

    def tick_cell(on):
        table = Table([[Tick(on)]], colWidths=[None])
        table.setStyle(TableStyle([('ALIGN', (0, 0), (-1, -1), 'CENTER'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                                   ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))
        return table

    def framed(rows):
        """Flowables in a bordered box that can split across pages (one row per flowable)."""
        table = Table([[r] for r in rows], colWidths=[width])
        table.setStyle(TableStyle([('BOX', (0, 0), (-1, -1), 0.8, black), ('LEFTPADDING', (0, 0), (-1, -1), 8 * mm),
                                   ('RIGHTPADDING', (0, 0), (-1, -1), 7 * mm), ('TOPPADDING', (0, 0), (-1, -1), 1),
                                   ('BOTTOMPADDING', (0, 0), (-1, -1), 1)]))
        return table

    def grid(rows, widths, extra=()):
        table = Table(rows, colWidths=widths)
        table.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.6, black), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                                   *extra]))
        return table

    # Page 1: sector box and secretariat box, side by side
    m = data['matrix']
    below, above = (not m['above_threshold']), m['above_threshold']
    mark = tick_cell
    matrix = grid([[p('SECTOR PROPOSER', tiny_c), p('CATEGORY', tiny_c), p('BUDGET BELOW RM 5K', tiny_c),
                    p('BUDGET ABOVE RM 5K', tiny_c)],
                   [p(m['sector'], cell_b), p('WITH SAF', tiny_c), mark(m['with_saf'] and below), mark(m['with_saf'] and above)],
                   ['', p('WITHOUT SAF', tiny_c), mark(not m['with_saf'] and below), mark(not m['with_saf'] and above)]],
                  [21 * mm, 19 * mm, 21 * mm, 21 * mm],
                  [('SPAN', (0, 1), (0, 2)), ('BACKGROUND', (3, 2), (3, 2), colors.HexColor('#BDBDBD'))])
    sec = data['secretariat']
    secretariat = grid([[p('APPROVAL<br/>(To be filled by secretariat)'.replace('<br/>', '\n'), tiny_c),
                         p(s['label'], tiny_c), mark(s['ticked'])] for s in sec],
                       [28 * mm, 18 * mm, 9 * mm], [('SPAN', (0, 0), (0, 3))])
    number = p(f'Approval no.: {data["approval_number"]}' if data['approval_number'] else '', small)
    top = Table([[matrix, '', [secretariat, Spacer(1, 1 * mm), number]]], colWidths=[84 * mm, width - 84 * mm - 55 * mm, 55 * mm])
    top.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                             ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))

    story = [top, p('*SAF – Student Activity Fund', small), Spacer(1, 3 * mm)]
    if LOGO.exists():
        story.append(Image(str(LOGO), width=58 * mm, height=58 * mm * 178 / 465))
    story += [Spacer(1, 3 * mm), Paragraph(f'<u>{escape(data["heading"])}</u>', heading), Spacer(1, 4 * mm)]
    memo = Table([[p(k, plain), p(':', plain), Paragraph(f'<b>{escape(v)}</b>', plain)] for k, v in data['memo']],
                 colWidths=[28 * mm, 5 * mm, width - 33 * mm])
    memo.setStyle(TableStyle([('LINEBELOW', (0, 0), (-1, -1), 0.5, black, None, (1, 2)),
                              ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 3)]))
    story += [memo, Spacer(1, 6 * mm)]
    objectives = [Paragraph(f'3.{i}&nbsp;&nbsp;&nbsp;{escape(o)}', indent) for i, o in enumerate(data['objectives'], 1)]
    story.append(framed([Spacer(1, 3 * mm), p('1.  Introduction', section), p(data['introduction'], indent),
                         p('2.  Background', section), p(data['background'], indent),
                         p('3.  Objectives', section), *objectives, Spacer(1, 4 * mm)]))
    story += [Spacer(1, 2 * mm), p('Remarks:', small)] + \
        [p(f'{i}. {r}', ParagraphStyle('r', parent=small, leftIndent=4 * mm)) for i, r in enumerate(data['remarks'], 1)]

    # Page 2: overview, justification, money, conclusion
    story.append(PageBreak())
    overview = grid([[p(k, cell_b), p(':', cell_b), p(v, cell)] for k, v in data['overview']],
                    [36 * mm, 6 * mm, width - 16 * mm - 36 * mm - 6 * mm - 10 * mm],
                    [('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)])
    inner = [Spacer(1, 3 * mm), p('4.  Program Overview', section), overview,
             p('5.  Justifications', section), p(data['justification'], indent),
             p('6.  Financial Implication (If Any)', section)]
    b = data['budget']
    if b:
        sources = [f'{label}\n{amount}' for label, amount in b['sources']]
        lines = max(len(b['rows']), len(sources))
        money_rows = [[p('No', cell_b), p('Item', cell_b), p('Price', cell_b), p('Quantity', cell_b),
                       p('Total (RM)', cell_b), p('Budget from', cell_b)]]
        for i in range(lines):
            r = b['rows'][i] if i < len(b['rows']) else None
            money_rows.append([p(r['no'] if r else '', cell_c), p(r['item'] if r else '', cell),
                               p(r['price'] if r else '', cell_r), p(r['quantity'] if r else '', cell_c),
                               p(r['total'] if r else '', cell_r),
                               p(sources[i] if i < len(sources) else '', ParagraphStyle('src', parent=cell_c, textColor=red))])
        money_rows.append(['', Paragraph('<b>Total</b>', cell_r), '', '', Paragraph(f'<b>{escape(b["total"])}</b>', cell_r), ''])
        t = len(money_rows) - 1
        inner += [grid(money_rows, [9 * mm, 47 * mm, 25 * mm, 20 * mm, 25 * mm, width - 16 * mm - 126 * mm - 10 * mm],
                       [('SPAN', (1, t), (3, t)), ('BACKGROUND', (0, 0), (-1, 0), grey)]),
                  Spacer(1, 4 * mm),
                  grid([[p(h, cell_b) for h in ('Budget Code', 'Allocation', 'Utilised', 'Balance', '')], [''] * 5],
                       [(width - 26 * mm) / 5] * 5, [('ROWHEIGHT', (0, 1), (-1, 1), 16 * mm),
                                                     ('BACKGROUND', (0, 0), (-1, 0), grey)]),
                  p('For Management & Finance use.', small)]
    else:
        inner.append(p('No budget is requested for this programme.', indent))
    inner += [p('7.  Conclusion', section), p(data['conclusion'], indent), Spacer(1, 6 * mm)]
    story.append(framed(inner))

    # Page 3: signature boxes and the Finance endorsement
    story.append(PageBreak())
    state_colours = {'signed': signed, 'rejected': red}

    def state_style(state):
        return ParagraphStyle(f's{state}', parent=cell_c, fontSize=8.5,
                              textColor=state_colours.get(state, colors.HexColor('#6B6B6B')))

    def signature(box):
        lines = []
        if box['state'] == 'signed':
            lines.append(Paragraph(f'<i>Signed online{", " + escape(box["date"]) if box["date"] else ""}</i>',
                                   state_style('signed')))
        elif box['state'] != 'not_required' or box['name']:
            lines.append(Paragraph(f'<i>{escape(STATE_TEXT[box["state"]])}</i>', state_style(box['state'])))
        if box['state'] == 'not_required' and not box['name']:
            lines.append(Paragraph(f'<i>{STATE_TEXT["not_required"]}</i>', state_style('not_required')))
        lines += [Spacer(1, 2 * mm), Paragraph(f'<b>{escape(box["name"])}</b>', cell_c), p(box['position'], cell_c),
                  p(box['unit'], cell_c)]
        if box['comment']:
            lines.append(Paragraph(f'<i>“{escape(box["comment"])}”</i>', ParagraphStyle('c', parent=cell_c, fontSize=8)))
        return lines

    side_style = ParagraphStyle('side', parent=cell, fontSize=7.5, leading=10)
    rows, styles = [], [('GRID', (0, 0), (-1, -1), 0.6, black), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE')]
    for pair in data['signatures']:
        top_row = len(rows)
        rows.append([p('Signature\nName:\nPosition:\nDate:\n(Compulsory)', side_style), p(pair[0]['heading'], cell_b),
                     p(pair[1]['heading'], cell_b)])
        rows.append(['', signature(pair[0]), signature(pair[1])])
        styles += [('SPAN', (0, top_row), (0, top_row + 1)), ('BACKGROUND', (1, top_row), (-1, top_row), grey),
                   ('TOPPADDING', (1, top_row + 1), (-1, top_row + 1), 9 * mm),
                   ('BOTTOMPADDING', (1, top_row + 1), (-1, top_row + 1), 7 * mm)]
    sig = Table(rows, colWidths=[22 * mm, (width - 22 * mm) * 0.48, (width - 22 * mm) * 0.52])
    sig.setStyle(TableStyle(styles))
    story += [Spacer(1, 2 * mm), sig, Spacer(1, 7 * mm)]

    def decision(d):
        boxes = Table([[tick_cell(d['chosen'] == i), Paragraph(f'<b>{escape(o)}</b>', cell)]
                       for i, o in enumerate(d['options'])], colWidths=[8 * mm, 32 * mm])
        boxes.setStyle(TableStyle([('BOX', (0, 0), (0, 0), 0.6, black), ('BOX', (0, 1), (0, 1), 0.6, black),
                                   ('VALIGN', (0, 0), (-1, -1), 'MIDDLE')]))
        comment = d['comment'] if d['state'] in ('signed', 'rejected') else ''
        status = Paragraph('<i>Signed online</i>', state_style('signed')) if d['state'] == 'signed' else \
            Paragraph(f'<i>{escape(STATE_TEXT[d["state"]])}</i>', state_style(d['state']))
        sign = [status, Spacer(1, 1 * mm), p('_' * 42, cell),
                Paragraph(f'<b>{escape(d["name"])}</b>', cell) if d['name'] else Spacer(1, 4 * mm),
                Paragraph(f'<b>{escape(d["position"])}</b>', cell), Paragraph(f'<b>{escape(d["unit"])}</b>', cell),
                Paragraph(f'<b>Date:</b> {escape(d["date"])}', cell)]
        sign_cell = Table([[sign]], colWidths=[100 * mm])
        sign_cell.setStyle(TableStyle([('LEFTPADDING', (0, 0), (-1, -1), 0)]))
        table = Table([[p(d['heading'], cell_b), ''], [p(d['comment_heading'], cell_b), p('DECISION', cell_b)],
                       [p(comment, cell), boxes], [sign_cell, '']],
                      colWidths=[width - 50 * mm, 50 * mm])
        table.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.6, black), ('SPAN', (0, 0), (1, 0)),
                                   ('SPAN', (0, 3), (1, 3)), ('BACKGROUND', (0, 0), (-1, 1), grey),
                                   ('VALIGN', (0, 2), (-1, 2), 'MIDDLE'), ('LEFTPADDING', (0, 3), (0, 3), 45 * mm),
                                   ('TOPPADDING', (0, 3), (0, 3), 8 * mm), ('BOTTOMPADDING', (0, 3), (0, 3), 4 * mm),
                                   ('TOPPADDING', (0, 2), (-1, 2), 4), ('BOTTOMPADDING', (0, 2), (-1, 2), 4)]))
        return table

    finance = [d for d in data['decisions'] if d['heading'].startswith('HEAD OF')]
    others = [d for d in data['decisions'] if not d['heading'].startswith('HEAD OF')]
    for d in finance:
        story.append(decision(d))
    if others:
        story.append(PageBreak())
        for d in others:
            story += [CondPageBreak(70 * mm), Spacer(1, 4 * mm), decision(d), Spacer(1, 6 * mm)]

    running = data['running_title']

    def later(canvas, doc):
        canvas.saveState()
        canvas.setFont('Helvetica-Bold', 8.5)
        canvas.setFillColor(red)
        canvas.drawRightString(A4[0] - 15 * mm, A4[1] - 12 * mm, running[:95])
        canvas.setFillColor(colors.HexColor('#6B6B6B'))
        canvas.setFont('Helvetica', 7)
        canvas.drawString(15 * mm, 9 * mm, 'Filled and signed on UniPact Campus. Each signature is recorded with the '
                                           'signer’s account, date and time.')
        canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, f'Page {doc.page}')
        canvas.restoreState()

    def first(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor('#6B6B6B'))
        canvas.setFont('Helvetica', 7)
        canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, 'Page 1')
        canvas.restoreState()

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title=running.title(), author=activity.club.name)
    doc.build(story, onFirstPage=first, onLaterPages=later)
    return buffer.getvalue()
