"""Documents an admin writes from UniPact's templates, e.g. a credit note, a proposal or an NDA.

Each kind lists its form fields, so the admin hub draws the form from here, and says how to fill in what
the platform already knows (`prefill`), check it (`prepare`) and draw it (`render`). The quotation, invoice
and official receipt are not here: the platform issues those itself as a project moves along.
"""
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction as db_transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from catalog import site_settings
from . import agreement_texts as texts
from . import issuer, pdf, statements
from .models import Invoice, IssuedDocument
from .numbering import next_number

ZERO = Decimal('0')
PLACEHOLDER = re.compile(r'\[[^\]\n]{3,}\]')
NBSP = '\xa0'
LEGAL_HINT = 'A template, not legal advice. Have a Malaysian lawyer review it before anyone signs.'


# ------------------------------------------------------------------
# Form fields
# ------------------------------------------------------------------

def field(name, label, type='text', required=False, **extra):
    """type: text, textarea, list (one per line), date, money, select, items (priced lines) or rows."""
    return {'name': name, 'label': label, 'type': type, 'required': required, **extra}


def party_fields(label, email=True, contact=True):
    fields = [
        field('party_name', f'{label} name', required=True),
        field('party_registration', 'Registration line', placeholder='Company No. 202301234567'),
        field('party_address', 'Address', 'textarea'),
    ]
    if contact:
        fields.append(field('party_attention', 'Contact person', placeholder='Name, phone or email'))
    if email:
        fields.append(field('party_email', 'Email to send it to', placeholder='name@company.com'))
    return fields


SIGNER = [field('signer_name', 'Signing for UniPact'), field('signer_position', 'Position at UniPact')]
THEIR_SIGNER = [field('party_signer_name', 'Signing for them', hint='Leave empty to fill in by hand.'),
                field('party_signer_position', 'Their position')]
ISSUED_ON = field('issued_on', 'Date', 'date', required=True)


def _money(value, name, allow_blank=True):
    text = str(value if value is not None else '').replace(',', '').strip()
    if not text:
        if allow_blank:
            return ''
        raise ValidationError({name: ['Enter an amount.']})
    try:
        number = Decimal(text)
    except InvalidOperation:
        number = None
    if number is None or not number.is_finite() or number < 0 or number != number.quantize(pdf.CENT) or number >= Decimal('1e8'):
        raise ValidationError({name: ['Enter an amount like 1500.00.']})
    return str(number.quantize(pdf.CENT))


def _date(value, name):
    if not value:
        return ''
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ValidationError({name: ['Use a date like 2026-12-31.']})


def _rows(value, spec):
    """Table rows as [{column: text}], leaving out the ones nobody filled in."""
    cleaned = []
    for row in value if isinstance(value, list) else []:
        row = row if isinstance(row, dict) else {}
        kept = {c['name']: (_money(row.get(c['name']), spec['name']) if c.get('type') == 'money' else str(row.get(c['name']) or '').strip()[:500])
                for c in spec['columns']}
        if any(kept.values()):
            cleaned.append(kept)
    return cleaned[:100]


def clean(kind, data):
    """The form's answers, checked and limited to the fields this kind has."""
    from . import quotations

    data, cleaned, missing = data if isinstance(data, dict) else {}, {}, {}
    for spec in KINDS[kind]['fields']:
        name, value = spec['name'], data.get(spec['name'])
        if spec['type'] == 'items':
            value = quotations.clean_line_items(value)[0]
        elif spec['type'] == 'rows':
            value = _rows(value, spec)
        elif spec['type'] == 'date':
            value = _date(value, name)
        elif spec['type'] == 'money':
            value = _money(value, name)
        else:
            value = str(value if value is not None else '').strip()[:10000 if spec['type'] in ('textarea', 'list') else 300]
            if spec['type'] == 'select' and value and 'options' in spec and value not in [key for key, _ in spec['options']]:
                raise ValidationError({name: ['Choose one of the options.']})
        if spec['required'] and not value:
            missing[name] = [f"{spec['label']} is needed."]
        leftover = PLACEHOLDER.search(value) if isinstance(value, str) else None
        if leftover:
            missing[name] = [f'Replace {leftover.group(0)} in "{spec["label"]}" first.']
        cleaned[name] = value
    if missing:
        raise ValidationError(missing)
    if cleaned.get('party_email'):
        try:
            validate_email(cleaned['party_email'])
        except DjangoValidationError:
            raise ValidationError({'party_email': ['Enter a valid email address.']})
    return cleaned


# ------------------------------------------------------------------
# What the platform already knows
# ------------------------------------------------------------------

def _today(days=0):
    return (timezone.localdate() + timedelta(days=days)).isoformat()


def _party(company):
    from .invoices import client_details

    if company is None:
        return {}
    client = client_details(company)
    return {'party_name': client['name'], 'party_registration': client['registration'], 'party_address': client['address'],
            'party_attention': client['attention'], 'party_email': company.user.email, 'party_signer_name': company.contact_name}


def _quotation_number(campaign):
    from .invoices import accepted_quotation

    quotation = accepted_quotation(campaign) if campaign else None
    return quotation.number if quotation else ''


def _remembered(user):
    """The signer and the registered owners, from the last document this admin wrote."""
    remembered = {}
    for data in IssuedDocument.objects.filter(created_by=user).order_by('-created_at').values_list('data', flat=True)[:20]:
        for name in ('signer_name', 'signer_position', 'owner_names'):
            if data.get(name):
                remembered.setdefault(name, data[name])
    return remembered


def prefill(kind, user, company=None, campaign=None):
    """(form values to start from, choices for the dropdowns that depend on the client)."""
    spec = KINDS[kind]
    names = {f['name'] for f in spec['fields']}
    values = {'issued_on': _today(), **{f['name']: f['default'] for f in spec['fields'] if 'default' in f},
              **_remembered(user), **_party(company)}
    if campaign:
        values.update(project=campaign.title, quotation_number=_quotation_number(campaign))
    if company and kind in ('LETTER', 'PROPOSAL'):
        values['party_attention'] = company.contact_name  # a name to address, not how to reach them
    values.update(spec['prefill'](company, campaign) if 'prefill' in spec else {})
    options = {}
    if 'invoice_number' in names and company:
        invoices = Invoice.objects.filter(company=company).exclude(status=Invoice.Status.VOID)
        if campaign:
            invoices = invoices.filter(campaign=campaign)
        options['invoice_number'] = [[i.number, f'{i.number} · RM {pdf.amount(i.gross)} · {i.project_title}'] for i in invoices]
    return {name: value for name, value in values.items() if name in names}, options


# ------------------------------------------------------------------
# Shared pieces of the drawings
# ------------------------------------------------------------------

def _client(data):
    return {'name': data['party_name'], 'registration': data.get('party_registration'), 'address': data.get('party_address'),
            'attention': data.get('party_attention')}


def _unipact_box(label, data, **extra):
    return pdf.signature(label, name=data.get('signer_name', ''), position=data.get('signer_position', ''),
                         organisation=settings.INVOICE_ISSUER_NAME, **extra)


def _their_box(label, data, **extra):
    return pdf.signature(label, name=data.get('party_signer_name', ''), position=data.get('party_signer_position', ''),
                         organisation=data['party_name'], **extra)


def _bank():
    details = issuer.details()
    if not details['bank_account_number']:
        return []
    return pdf.payment_block(details['bank_name'], details['bank_account_name'], details['bank_account_number'])


def _rich(text, values):
    """One paragraph of a template with the admin's answers filled in (escaped)."""
    return text.format_map({k: pdf.escape(str(v)).replace('\n', '<br/>') for k, v in values.items()}).strip()


def _clauses(clauses, values, numbered=True):
    """Numbered clauses, "1. Purpose" with "1.1", "1.2"... paragraphs under it."""
    story = []
    for number, (heading, paragraphs) in enumerate(clauses, start=1):
        story += [pdf.CondPageBreak(50), pdf.Spacer(1, 7), pdf.p(f'{number}. {heading}', pdf.NAME), pdf.Spacer(1, 2)]
        step = 0
        # Answers given one per line become numbered paragraphs of their own
        expanded = [(None, line) for paragraph in paragraphs if paragraph.endswith('#}') for line in pdf.lines_of(values[paragraph[1:-2]])]
        expanded += [(paragraph, None) for paragraph in paragraphs if not paragraph.endswith('#}')]
        for paragraph, answer in expanded:
            if answer is not None:
                step += 1
                story.append(pdf.Paragraph(f'<b>{number}.{step}</b>&nbsp;&nbsp;{pdf.escape(answer)}', pdf.CLAUSE))
            elif paragraph.startswith('{') and paragraph.endswith('*}'):
                story += pdf.bullets(pdf.lines_of(values[paragraph[1:-2]]))
            elif paragraph.startswith('- '):
                story += pdf.bullets([paragraph[2:]])
            elif _rich(paragraph, values):
                step += 1
                label = f'<b>{number}.{step}</b>&nbsp;&nbsp;' if numbered else ''
                story.append(pdf.Paragraph(label + _rich(paragraph, values), pdf.CLAUSE))
    return story


def _agreement_values(data):
    """The template's blanks. The _c ones are optional parts, with their own comma."""
    return {
        # The sentences end with their own full stop, except where the answer is the whole paragraph
        **{k: v if k in ('financial_notes', 'share_notes') else v.rstrip('. ') for k, v in data.items() if isinstance(v, str)},
        'issuer': settings.INVOICE_ISSUER_NAME, 'issuer_reg': settings.INVOICE_ISSUER_REGISTRATION_NO,
        'issuer_address': ' '.join(issuer.details()['company_address'].split()), 'agreement_date': pdf.long_date(data['issued_on']),
        'party_registration_c': f", {data['party_registration']}" if data.get('party_registration') else '',
        'party_address_c': f", of {' '.join(data['party_address'].split())}" if data.get('party_address') else '',
    }


def _paragraphs(lines, values):
    return [pdf.Paragraph(_rich(line, values), pdf.CLAUSE) for line in lines]


# ------------------------------------------------------------------
# Sales and finance
# ------------------------------------------------------------------

def _prepare_credit_note(data, company, campaign):
    invoice = Invoice.objects.filter(company=company, number=data['invoice_number']).exclude(status=Invoice.Status.VOID).first()
    if invoice is None:
        raise ValidationError({'invoice_number': ["Choose one of this client's invoices."]})
    credited = sum((d.amount for d in IssuedDocument.objects.filter(kind='CREDIT_NOTE', company=company, cancelled_at__isnull=True)
                    if d.data.get('invoice_number') == invoice.number), ZERO)
    amount, left = pdf.items_total(data['items']), invoice.gross - credited
    if amount > left:
        raise ValidationError({'items': [f'Only RM {pdf.amount(left)} of {invoice.number} is left to credit.']})
    if data['settlement'] == 'REFUNDED' and not data['settled_on']:
        raise ValidationError({'settled_on': ['Enter the date of the refund.']})
    if data['settlement'] == 'OFFSET' and not data['offset_invoice']:
        raise ValidationError({'offset_invoice': ['Enter the invoice it is taken off.']})
    data.update(invoice_date=timezone.localtime(invoice.issued_at).date().isoformat(), invoice_total=str(invoice.gross), credited_before=str(credited))
    return amount


def _render_credit_note(number, data):
    settled = {
        'REFUNDED': f"Refunded to the client's account on {pdf.long_date(data['settled_on'])}.",
        'OFFSET': f"Offset against invoice {data['offset_invoice']}.",
        'HELD': 'Held as credit for future work.',
    }[data['settlement']]
    amount, total, before = pdf.items_total(data['items']), Decimal(data['invoice_total']), Decimal(data['credited_before'])
    return 'CREDIT NOTE', [
        *pdf.header('CREDIT NOTE', [('Credit Note No', number), ('Date', pdf.long_date(data['issued_on'])),
                                    ('Original invoice', data['invoice_number']), ('Invoice date', pdf.long_date(data['invoice_date']))]),
        *pdf.side_by_side(pdf.unipact_party('FROM'), pdf.client_party('CREDIT TO', _client(data), attention=False)),
        pdf.p('REASON FOR CREDIT', pdf.LABEL), pdf.Spacer(1, 3), pdf.p(data['reason']), pdf.Spacer(1, 10),
        *pdf.items_table(data['items']),
        *pdf.totals([('Original invoice total', total), *([('Credited earlier', -before)] if before else []), ('Credit amount (RM)', amount),
                     ('Revised invoice total', total - before - amount)],
                    strong='Credit amount (RM)'),
        *pdf.section('HOW THE CREDIT IS SETTLED'), *pdf.bullets([settled]),
        *pdf.signatures(_unipact_box('AUTHORISED BY', data, signed_on=None, extra=())),
    ]


def _prefill_statement(company, campaign):
    today = timezone.localdate()
    return {'period_from': today.replace(day=1).isoformat(), 'period_to': today.isoformat()}


def _prepare_statement(data, company, campaign):
    start, end = date.fromisoformat(data['period_from']), date.fromisoformat(data['period_to'])
    if end < start:
        raise ValidationError({'period_to': ['The period must end after it starts.']})
    data.update(statements.statement(company, start, end), account=f'C-{company.pk:04d}')
    return Decimal(data['total'])


def _render_statement(number, data):
    def cell(value):
        return pdf.amount(value) if value else ''

    rows = [[pdf.p(pdf.short_date(r['date']), pdf.SMALL_CELL), pdf.p(r['document'], pdf.SMALL_CELL), pdf.p(r['reference'], pdf.SMALL_CELL),
             pdf.p(r['description'], pdf.SMALL_CELL), *[pdf.p(cell(r[k]), pdf.SMALL_RIGHT) for k in ('debit', 'credit', 'balance')]]
            for r in data['rows']]
    ageing = data['ageing']
    return 'STATEMENT OF ACCOUNT', [
        *pdf.header('STATEMENT OF ACCOUNT', [
            ('Statement No', number), ('Statement date', pdf.long_date(data['issued_on'])),
            ('Period', f"{pdf.long_date(data['period_from'])} – {pdf.long_date(data['period_to'])}"), ('Account', data['account'])]),
        *pdf.side_by_side(pdf.unipact_party('FROM'), pdf.client_party('TO', _client(data))),
        pdf.grid(['DATE', 'DOCUMENT', 'REFERENCE', 'DESCRIPTION', 'DEBIT', 'CREDIT', 'BALANCE'], rows,
                 [1400, 1150, 1500, 2396, 1100, 1100, 1100], right=(4, 5, 6)),
        *pdf.section('AGEING OF BALANCE'),
        pdf.grid(['CURRENT', '1–30 DAYS', '31–60 DAYS', '61–90 DAYS', 'OVER 90 DAYS'],
                 [[pdf.amount(ageing[key]) for _, key in statements.AGES]], [1] * 5),
        *pdf.totals([('Total amount due (RM)', data['total'])], strong='Total amount due (RM)'),
        pdf.Spacer(1, 8), pdf.p('If your records differ from this statement, please let us know within 14 days.'),
        *_bank(),
    ]


REMINDERS = [('FIRST', 'First reminder'), ('SECOND', 'Second reminder'), ('FINAL', 'Final notice')]


def _prepare_reminder(data, company, campaign):
    overdue = statements.overdue_invoices(company)
    if not overdue:
        raise ValidationError({'party_name': ['This client has no overdue invoices, so there is nothing to remind them about.']})
    data['invoices'] = overdue
    return sum((Decimal(i['amount']) for i in overdue), ZERO)


def _render_reminder(number, data):
    projects = sorted({i['project'] for i in data['invoices']})
    subject = f"{dict(REMINDERS)[data['level']]} – outstanding payment for {', '.join(projects)}"
    client, reach = _client(data), ' / '.join(c for c in (issuer.details()['contact_email'], issuer.details()['contact_phone']) if c)
    story = [
        *pdf.header('PAYMENT REMINDER', [('Ref', number), ('Date', pdf.long_date(data['issued_on']))]),
        pdf.p(client['name'], pdf.NAME),
        *[pdf.p(line, pdf.SOFT) for line in (client['registration'], client['address'], f"Attn: {client['attention']}" if client['attention'] else '') if line],
        pdf.Spacer(1, 12), pdf.p(f"Dear {data['salutation'] or 'Sir / Madam'},"), pdf.Spacer(1, 8),
        pdf.p(f'Re: {subject}', pdf.NAME), pdf.Spacer(1, 8),
        pdf.p('Our records show that the following invoice(s) remain unpaid past their due date:'), pdf.Spacer(1, 6),
        pdf.grid(['INVOICE NO.', 'INVOICE DATE', 'DUE DATE', 'DAYS OVERDUE', 'AMOUNT (RM)'],
                 [[i['number'], pdf.long_date(i['issued']), pdf.long_date(i['due']), str(i['days']), pdf.amount(i['amount'])] for i in data['invoices']],
                 [2100, 2100, 2100, 1600, 1846], right=(4,)),
        *pdf.totals([('Total outstanding (RM)', sum((Decimal(i['amount']) for i in data['invoices']), ZERO))], strong='Total outstanding (RM)'),
        pdf.Spacer(1, 10),
        pdf.p(f"We would appreciate payment by {pdf.long_date(data['pay_by'])}. If you have already paid, please send us the proof of payment "
              'and ignore this reminder.'), pdf.Spacer(1, 6),
    ]
    if data['level'] == 'FINAL':
        story += [pdf.p('If payment is not received by this date, UniPact will pause work on open Job Orders and may take further steps to '
                        'recover the amount, in line with the Client Service Agreement.'), pdf.Spacer(1, 6)]
    story += [pdf.p('If there is a problem with the invoice or you need a payment plan, please contact us'
                    f"{f' at {reach}' if reach else ''} so we can sort it out."), *_bank(), *_sign_off(data)]
    return 'PAYMENT REMINDER', story


def _sign_off(data):
    return [pdf.KeepTogether([
        pdf.Spacer(1, 14), pdf.p('Yours sincerely,'), pdf.Spacer(1, 34), pdf.p(data['signer_name'], pdf.BOLD),
        *([pdf.p(data['signer_position'])] if data['signer_position'] else []), pdf.p(settings.INVOICE_ISSUER_NAME)])]


PO_TERMS = [
    'Quote this PO number on all invoices, delivery orders and correspondence.',
    'Goods or services must match the description and specification above. UniPact may reject items that do not.',
    'Payment is made within the payment terms above, after delivery is accepted and a valid invoice is received.',
    'If delivery is late, UniPact may cancel the undelivered part of this order without charge.',
    'For design, software or content work, all rights in the deliverables pass to UniPact once paid in full.',
    'Vendor keeps all UniPact and client information confidential.',
]


def _prepare_purchase_order(data, company, campaign):
    return pdf.items_total(data['items']) + Decimal(data['other_charges'] or 0)


def _render_purchase_order(number, data):
    subtotal, other = pdf.items_total(data['items']), Decimal(data['other_charges'] or 0)
    return 'PURCHASE ORDER', [
        *pdf.header('PURCHASE ORDER', [('PO No', number), ('Date', pdf.long_date(data['issued_on'])), ('Required by', pdf.long_date(data['required_by'])),
                                       ('Payment terms', data['payment_terms']), ('Vendor quote', data['vendor_quote'])]),
        *pdf.side_by_side(pdf.unipact_party('BUYER'), pdf.client_party('VENDOR', _client(data))),
        *([pdf.pair('Deliver to', data['deliver_to']), pdf.Spacer(1, 6)] if data['deliver_to'] else []),
        *pdf.items_table(data['items']),
        *pdf.totals([('Subtotal', subtotal), ('Delivery / other charges', other), ('Total (RM)', subtotal + other)], strong='Total (RM)'),
        *pdf.section('TERMS'), *pdf.bullets(PO_TERMS),
        *pdf.signatures(_unipact_box('AUTHORISED BY UNIPACT', data), _their_box('ACCEPTED BY VENDOR', data)),
    ]


def _prefill_proposal(company, campaign):
    if campaign is None:
        return {}
    from campaigns.billing import milestone_fees

    milestones = [{'title': m.title, 'amount': str(fee)} for m, fee in milestone_fees(campaign)]
    return {'title': campaign.title, 'goals': campaign.description,
            'investment': milestones or [{'title': campaign.title, 'amount': str(campaign.budget)}]}


def _prepare_proposal(data, company, campaign):
    data['revisions'] = site_settings.get('free_revisions')  # kept, so the same proposal prints the same later
    return sum((Decimal(row['amount'] or 0) for row in data['investment']), ZERO)


def _render_proposal(number, data):
    def table(headings, rows, widths, right=()):
        return [pdf.grid(headings, rows, widths, right=right), pdf.Spacer(1, 4)]

    total = sum((Decimal(row['amount'] or 0) for row in data['investment']), ZERO)
    contact = ' · '.join(part for part in (
        ', '.join(x for x in (data['signer_name'], data['signer_position']) if x), issuer.details()['contact_email'],
        issuer.details()['contact_phone'], 'unipact.my') if part)
    why = [
        'Verified university talent, managed and quality-checked by UniPact. You deal with one accountable team.',
        'Milestone payments: funds are released only after you accept each deliverable.',
        f"{data.get('revisions', 2)} rounds of minor revisions on every deliverable, and 30 days of free bug fixes on software.",
        'If a team member becomes unavailable, we replace them at no extra cost.', *pdf.lines_of(data['past_results'])]
    steps = ['Confirm this proposal or tell us what to change.', 'We send the quotation and Client Service Agreement for signing.',
             'Milestone 1 payment and kickoff meeting' + (f" on {pdf.long_date(data['kickoff'])}." if data['kickoff'] else '.')]
    sections = [('Summary', [pdf.p(data['summary'])]), ('Your goals', pdf.bullets(pdf.lines_of(data['goals']))),
                ('Our proposed solution', [pdf.p(data['solution'])]),
                ('Scope and deliverables', [
                    *table(['NO.', 'DELIVERABLE', 'DESCRIPTION'],
                           [[str(i), pdf.p(r['deliverable'], pdf.BOLD), r['description']] for i, r in enumerate(data['deliverables'], start=1)], [600, 3400, 5746]),
                    *([pdf.pair('Not included', '; '.join(pdf.lines_of(data['excluded'])))] if data['excluded'] else [])]),
                ('Timeline', table(['PHASE', 'ACTIVITIES', 'DURATION'], [[r['phase'], r['activities'], r['duration']] for r in data['timeline']], [2600, 5146, 2000])
                 if data['timeline'] else []),
                ('Investment', [
                    *table(['NO.', 'MILESTONE', 'AMOUNT (RM)'],
                           [[str(i), r['title'], pdf.amount(r['amount'] or 0)] for i, r in enumerate(data['investment'], start=1)], [600, 7146, 2000], right=(2,)),
                    *pdf.totals([('Total (RM)', total)], strong='Total (RM)'), pdf.Spacer(1, 6),
                    pdf.p('Each milestone is paid before work on it starts and held until you accept the deliverable. A formal quotation follows '
                          'once you approve this proposal.')]),
                ('Why UniPact', pdf.bullets(why)), ('Next steps', pdf.bullets(steps))]
    story = [
        *pdf.header('PROPOSAL', [('Ref', number), ('Date', pdf.long_date(data['issued_on'])), ('Prepared for', data['party_name']),
                                 ('Valid until', pdf.long_date(data['valid_until']))]),
        pdf.p(data['title'], pdf.BIG), pdf.Spacer(1, 3),
        pdf.p(f"Prepared for {', '.join(x for x in (data['party_attention'], data['party_name']) if x)}", pdf.SOFT),
    ]
    for i, (heading, body) in enumerate([s for s in sections if s[1]], start=1):
        story += [pdf.CondPageBreak(80), pdf.Spacer(1, 10), pdf.p(f'{i}. {heading}', pdf.HEADING), pdf.Spacer(1, 4), *body]
    return 'PROPOSAL', [*story, *pdf.section('CONTACT'), pdf.p(contact)]


def _render_change_request(number, data):
    return 'CHANGE REQUEST', [
        *pdf.header('CHANGE REQUEST', [('CR No', number), ('Date', pdf.long_date(data['issued_on'])), ('Project', data['project']),
                                       ('Original quotation', data['quotation_number'])]),
        *pdf.side_by_side(pdf.unipact_party('SERVICE PROVIDER', short=True), pdf.client_party('CLIENT', {**_client(data), 'address': ''}, attention=False)),
        *pdf.section('CHANGE REQUESTED'),
        pdf.grid(['ITEM', 'DETAILS'], [['Requested by', data['requested_by']], ['Description of change', data['change']], ['Reason', data['reason']],
                                       ['Affected deliverables', data['affected']]], [2600, 7146]),
        *pdf.section('IMPACT'),
        pdf.grid(['AREA', 'EFFECT', 'VALUE'], [['Scope', data['scope_effect'], ''], ['Timeline', data['timeline_effect'], data['timeline_value']],
                                               ['Cost', data['cost_effect'], data['cost_value']]], [1800, 5446, 2500]),
        *pdf.section('TERMS'), *pdf.bullets([
            'Under the Client Service Agreement, work outside the original Job Order is a new Job Order.',
            'Work on this change starts only after this form is signed and any additional payment is received.',
            'All other terms of the original quotation stay the same.']),
        *pdf.section('DECISION', needs=200),
        pdf.p((NBSP * 8).join(f'[{NBSP * 4}] {choice}' for choice in ('Approved', f"Approved with changes: {'_' * 30}", 'Rejected'))),
        *pdf.signatures(_their_box('CLIENT APPROVAL', data), _unipact_box('FOR UNIPACT', data)),
    ]


def _prefill_handover(company, campaign):
    if campaign is None:
        return {}
    from campaigns.models import Milestone

    words = {Milestone.Status.APPROVED: 'Accepted', Milestone.Status.SUBMITTED: 'Delivered'}
    return {'deliverables': [{'deliverable': m.title, 'status': words.get(m.status, 'In progress'), 'remarks': ''}
                             for m in campaign.milestones.order_by('step_number', 'id')]}


def _render_handover(number, data):
    story = [
        *pdf.header('COMPLETION & HANDOVER', [('Ref', number), ('Date', pdf.long_date(data['issued_on'])), ('Project', data['project']),
                                              ('Quotation / Job Order', data['quotation_number'])]),
        *pdf.side_by_side(pdf.unipact_party('DELIVERED BY', short=True), pdf.client_party('DELIVERED TO', {**_client(data), 'address': ''}, attention=False)),
    ]
    warranty = []
    if data['warranty_from'] and data['warranty_to']:
        warranty.append(f"Free bug fixes for defects against the Job Order from {pdf.long_date(data['warranty_from'])} to "
                        f"{pdf.long_date(data['warranty_to'])} (30 days after acceptance).")
    warranty.append(f"Ongoing support or maintenance after that: {data['support'] or 'none'}.")
    sections = [
        ('DELIVERABLES', [pdf.grid(['NO.', 'DELIVERABLE', 'STATUS', 'REMARKS'],
                                   [[str(i), r['deliverable'], r['status'], r['remarks']] for i, r in enumerate(data['deliverables'], start=1)],
                                   [600, 4146, 1800, 3200])]),
        ('ACCOUNTS, ACCESS AND LOGINS HANDED OVER', [
            pdf.grid(['SYSTEM / ACCOUNT', 'ADMIN LOGIN OR OWNER EMAIL', "REGISTERED IN CLIENT'S NAME?", 'HANDED TO'],
                     [[r['system'], r['login'], r['in_client_name'], r['handed_to']] for r in data['accounts']], [2500, 3046, 2200, 2000]),
            pdf.Spacer(1, 4),
            pdf.p(f"Passwords are shared separately{' by ' + data['password_method'] if data['password_method'] else ''}, not written on this form. "
                  'The client should change all passwords after handover.', pdf.SOFT)] if data['accounts'] else []),
        ('DOCUMENTS HANDED OVER', pdf.bullets(pdf.lines_of(data['documents']))),
        ('WARRANTY AND SUPPORT', pdf.bullets(warranty)),
        ('CLIENT CONFIRMATION', [pdf.p(
            'We confirm that the deliverables above match the Job Order and are accepted, and that we have received the accounts and documents '
            f"listed. Any remaining items: {data['remaining'] or 'none'}.")]),
    ]
    for i, (heading, body) in enumerate([s for s in sections if s[1]], start=1):
        story += [*pdf.section(f'{i}. {heading}'), *body]
    return 'COMPLETION & HANDOVER', [*story, *pdf.signatures(_their_box('ACCEPTED BY CLIENT', data), _unipact_box('HANDED OVER BY UNIPACT', data))]


# ------------------------------------------------------------------
# Agreements and letters
# ------------------------------------------------------------------

def _witnesses(left, right, line):
    def box(label):
        return pdf.signature(label, position='', organisation=None, signed_on=None, extra=()) if line == 'Position' else [
            *pdf.signature(label, organisation=None, signed_on=None, extra=())[:-1], pdf.p(f'{line}:')]
    return pdf.signatures(box(left), box(right))


def _render_nda(number, data):
    values = _agreement_values(data)
    return 'NON-DISCLOSURE AGREEMENT', [
        *pdf.header('NON-DISCLOSURE AGREEMENT', [('Ref', number), ('Date', values['agreement_date'])]),
        *_paragraphs(texts.NDA_INTRO, values), *_clauses(texts.NDA, values),
        *pdf.signatures(_unipact_box('FOR UNIPACT', data), _their_box('FOR THE OTHER PARTY', data)),
    ]


def _render_partnership(number, data):
    values = _agreement_values(data)
    chosen = ' '.join(f"[{'X' if key == data['partnership_type'] else NBSP * 3}] {name}: {meaning}" for key, name, meaning in texts.PARTNERSHIP_TYPES)
    values['partnership_type_text'] = chosen
    return 'PARTNERSHIP AGREEMENT', [
        *pdf.header('PARTNERSHIP AGREEMENT', [('Ref', number), ('Date', values['agreement_date'])]),
        *_paragraphs(texts.PARTNERSHIP_INTRO, values), *_clauses(texts.PARTNERSHIP, values),
        *pdf.signatures(_unipact_box('FOR UNIPACT', data), _their_box('FOR THE PARTNER', data)), *_witnesses('WITNESS', 'WITNESS', 'NRIC'),
    ]


def _render_loi(number, data):
    values = _agreement_values(data)

    def represented(name, position):
        return f"Represented by {', '.join(x for x in (name, position) if x)}" if name else ''

    parties = pdf.side_by_side(
        pdf.party('PARTY A', data['party_name'], [data['party_registration'], represented(data['party_signer_name'], data['party_signer_position'])]),
        pdf.party('PARTY B', settings.INVOICE_ISSUER_NAME, [f'Registration no. {settings.INVOICE_ISSUER_REGISTRATION_NO}',
                                                            represented(data['signer_name'], data['signer_position'])]))
    # "1. The parties" comes before the numbered clauses, so those start at 2
    clauses = _clauses([('The parties', []), *texts.LOI_AFTER_PARTIES], values, numbered=False)
    return 'LETTER OF INTENT', [
        *pdf.header('LETTER OF INTENT', [('Reference', number), ('Date', values['agreement_date'])]),
        pdf.p(data['title'], pdf.BIG), pdf.Spacer(1, 5), *_paragraphs(texts.LOI_INTRO, values),
        *clauses[:4], *parties, *clauses[4:],
        *pdf.signatures(_their_box('FOR PARTY A', data, extra=('Official stamp',)), _unipact_box('FOR UNIPACT', data)),
    ]


def _render_mou(number, data):
    values = _agreement_values(data)
    values['loi_date'] = pdf.long_date(data['loi_date'])
    background = texts.MOU_BACKGROUND_LOI if data['loi_reference'] and data['loi_date'] else texts.MOU_BACKGROUND
    return 'MEMORANDUM OF UNDERSTANDING', [
        *pdf.header('MEMORANDUM OF UNDERSTANDING', [('Ref', number), ('Date', values['agreement_date'])]),
        *_paragraphs([*texts.MOU_INTRO, background], values), *_clauses(texts.MOU, values),
        *pdf.signatures(_their_box('FOR PARTY A', data, extra=('Official stamp',)), _unipact_box('FOR UNIPACT', data)),
        *_witnesses('WITNESS FOR PARTY A', 'WITNESS FOR UNIPACT', 'Position'),
    ]


def _render_letter(number, data):
    return 'LETTER', [
        *pdf.header('CAMPUS TO CAREER', [('Ref', number), ('Date', pdf.long_date(data['issued_on']))]),
        *([pdf.p(data['party_attention'], pdf.BOLD)] if data['party_attention'] else []), pdf.p(data['party_name'], pdf.BOLD),
        *([pdf.p(data['party_address'])] if data['party_address'] else []), pdf.Spacer(1, 14),
        pdf.p(f"SUBJECT: {data['subject']}", pdf.NAME), pdf.Spacer(1, 10), pdf.p(f"Dear {data['salutation'] or 'Sir / Madam'},"), pdf.Spacer(1, 8),
        *[flow for paragraph in re.split(r'\n\s*\n', data['body']) for flow in (pdf.p(paragraph.strip()), pdf.Spacer(1, 8))],
        *_sign_off(data),
    ]


# ------------------------------------------------------------------
# The kinds
# ------------------------------------------------------------------

FINANCE, PROJECTS, AGREEMENTS = 'Finance', 'Projects', 'Agreements and letters'
OWNERS = field('owner_names', "UniPact's registered owner name(s)", required=True, hint='As on the SSM certificate. Remembered for next time.')

# client: 'required' (one on the platform) or 'optional' (type the details, for someone with no account)
KINDS = {
    'STATEMENT': {
        'title': 'Statement of account', 'group': FINANCE, 'series': 'UP-SOA', 'client': 'required',
        'about': 'Everything invoiced and paid by a client, and what they still owe.',
        'fields': [ISSUED_ON, field('period_from', 'From', 'date', True), field('period_to', 'To', 'date', True), *party_fields('Client')],
        'prefill': _prefill_statement, 'prepare': _prepare_statement, 'render': _render_statement,
    },
    'REMINDER': {
        'title': 'Payment reminder', 'group': FINANCE, 'series': 'UNIPACT/REM', 'client': 'required',
        'about': "Lists the client's overdue invoices and asks for payment.",
        'fields': [ISSUED_ON, field('level', 'Which reminder', 'select', True, options=REMINDERS, default='FIRST'), field('pay_by', 'Ask for payment by', 'date', True),
                   *party_fields('Client'), field('salutation', 'Dear...', placeholder='Encik Hafiz'), field('signer_name', 'Signed by', required=True),
                   field('signer_position', 'Position at UniPact')],
        'prefill': lambda company, campaign: {'pay_by': _today(7), 'salutation': company.contact_name if company else ''},
        'prepare': _prepare_reminder, 'render': _render_reminder,
    },
    'CREDIT_NOTE': {
        'title': 'Credit note', 'group': FINANCE, 'series': 'UP-CN', 'client': 'required',
        'about': 'Takes an amount off an invoice already sent, e.g. an overcharge or a cancelled milestone.',
        'hint': "This goes on the client's statement. It doesn't change the project price or send any money: do that separately.",
        'fields': [ISSUED_ON, field('invoice_number', 'Original invoice', 'select', True), field('reason', 'Reason for credit', 'textarea', True),
                   field('items', 'Items credited', 'items', True),
                   field('settlement', 'How it is settled', 'select', True, default='HELD', options=[
                       ('HELD', 'Held as credit for future work'), ('OFFSET', 'Offset against an invoice'), ('REFUNDED', "Refunded to the client's account")]),
                   field('offset_invoice', 'Offset against invoice no.', hint='Only when offsetting.'),
                   field('settled_on', 'Date refunded', 'date', hint='Only for a refund.'), *party_fields('Client', contact=False), *SIGNER],
        'prepare': _prepare_credit_note, 'render': _render_credit_note,
    },
    'PURCHASE_ORDER': {
        'title': 'Purchase order', 'group': FINANCE, 'series': 'UP-PO', 'client': 'none',
        'about': 'For something UniPact buys from a vendor or supplier.',
        'fields': [ISSUED_ON, *party_fields('Vendor'), field('required_by', 'Required by', 'date'),
                   field('payment_terms', 'Payment terms', default='30 days from accepted invoice'), field('vendor_quote', 'Vendor quotation no.'),
                   field('deliver_to', 'Deliver to', placeholder='Address, or an email for digital delivery'), field('items', 'Items', 'items', True),
                   field('other_charges', 'Delivery / other charges (RM)', 'money'), *SIGNER],
        'prepare': _prepare_purchase_order, 'render': _render_purchase_order,
    },
    'PROPOSAL': {
        'title': 'Proposal', 'group': PROJECTS, 'series': 'UNIPACT/PROP', 'client': 'optional',
        'about': 'What UniPact would do for a client, before the quotation.',
        'fields': [ISSUED_ON, field('valid_until', 'Valid until', 'date', True), *party_fields('Client'),
                   field('title', 'Proposal title', required=True, placeholder='A booking system for ...'),
                   field('summary', 'Summary', 'textarea', True, placeholder='What the client needs, what UniPact will deliver, by when and for how much.'),
                   field('goals', 'Their goals', 'list', True, hint='One per line.'),
                   field('solution', 'Our proposed solution', 'textarea', True, placeholder="In the client's language, not technical jargon."),
                   field('deliverables', 'Deliverables', 'rows', True, columns=[
                       {'name': 'deliverable', 'label': 'Deliverable'}, {'name': 'description', 'label': 'What it is and does'}]),
                   field('excluded', 'Not included', 'list', hint='One per line.'),
                   field('timeline', 'Timeline', 'rows', columns=[
                       {'name': 'phase', 'label': 'Phase'}, {'name': 'activities', 'label': 'Activities'}, {'name': 'duration', 'label': 'Duration'}],
                       default=[{'phase': 'Discovery', 'activities': 'Requirements, access, content from client', 'duration': '1 week'},
                                {'phase': 'Build', 'activities': 'Design, development, reviews', 'duration': ''},
                                {'phase': 'Launch and handover', 'activities': 'Testing, go-live, handover of logins', 'duration': '1 week'}]),
                   field('investment', 'Investment', 'rows', True, columns=[
                       {'name': 'title', 'label': 'Milestone'}, {'name': 'amount', 'label': 'Amount (RM)', 'type': 'money'}]),
                   field('past_results', 'Relevant past project or result', 'list'), field('kickoff', 'Kickoff meeting', 'date'),
                   field('signer_name', 'UniPact contact', required=True), field('signer_position', 'Position at UniPact')],
        'prefill': lambda company, campaign: {'valid_until': _today(30), **_prefill_proposal(company, campaign)},
        'prepare': _prepare_proposal, 'render': _render_proposal,
    },
    'CHANGE_REQUEST': {
        'title': 'Change request', 'group': PROJECTS, 'series': 'UP-CR', 'client': 'required', 'project': True,
        'about': 'Extra or changed work after the quotation was accepted. The client signs it before the work starts.',
        'fields': [ISSUED_ON, field('project', 'Project', required=True), field('quotation_number', 'Original quotation'),
                   *party_fields('Client', contact=False), field('requested_by', 'Requested by', required=True, placeholder='Name, position, date'),
                   field('change', 'What should change', 'textarea', True), field('reason', 'Why', 'textarea'),
                   field('affected', 'Affected deliverables or milestones'), field('scope_effect', 'Effect on the scope', 'textarea'),
                   field('timeline_effect', 'Effect on the timeline', placeholder='New delivery date'),
                   field('timeline_value', 'Extra time', placeholder='+ 5 working days'),
                   field('cost_effect', 'Effect on the cost', placeholder='Additional work'), field('cost_value', 'Extra cost', placeholder='RM 500.00'),
                   *THEIR_SIGNER, *SIGNER],
        'render': _render_change_request,
    },
    'HANDOVER': {
        'title': 'Completion and handover', 'group': PROJECTS, 'series': 'UP-HO', 'client': 'required', 'project': True,
        'about': 'What was delivered at the end of a project, for the client to sign.',
        'hint': 'Never write passwords here. Share them separately.',
        'fields': [ISSUED_ON, field('project', 'Project', required=True), field('quotation_number', 'Quotation / Job Order'),
                   *party_fields('Client', contact=False),
                   field('deliverables', 'Deliverables', 'rows', True, columns=[
                       {'name': 'deliverable', 'label': 'Deliverable'}, {'name': 'status', 'label': 'Status'}, {'name': 'remarks', 'label': 'Link or location'}]),
                   field('accounts', 'Accounts and logins handed over', 'rows', columns=[
                       {'name': 'system', 'label': 'System'}, {'name': 'login', 'label': 'Login or owner email'},
                       {'name': 'in_client_name', 'label': "In client's name? (Yes / No)"}, {'name': 'handed_to', 'label': 'Handed to'}]),
                   field('password_method', 'Passwords are shared by', placeholder='a phone call'),
                   field('documents', 'Documents handed over', 'list', hint='One per line, e.g. user guide, design files, renewal dates.'),
                   field('warranty_from', 'Free bug fixes from', 'date', hint='Software only. Empty for other work.'), field('warranty_to', 'Until', 'date'),
                   field('support', 'Support after that', placeholder='none / quoted separately / plan name'),
                   field('remaining', 'Remaining items', placeholder='none'), *THEIR_SIGNER, *SIGNER],
        'prefill': _prefill_handover, 'render': _render_handover,
    },
    'NDA': {
        'title': 'Non-disclosure agreement', 'group': AGREEMENTS, 'series': 'UNIPACT/NDA', 'client': 'optional',
        'about': 'Keeps information shared in both directions confidential.', 'hint': LEGAL_HINT,
        'fields': [ISSUED_ON, OWNERS, *party_fields('Other party', contact=False),
                   field('purpose', 'They want to share information to...', required=True, placeholder='discuss a software project for the Other Party'),
                   field('sharing_period', 'Covers information shared for', required=True, default='12 months'),
                   field('confidentiality_years', 'Stays confidential for (years)', required=True, default='2'), *THEIR_SIGNER, *SIGNER],
        'render': _render_nda,
    },
    'PARTNERSHIP': {
        'title': 'Partnership agreement', 'group': AGREEMENTS, 'series': 'UNIPACT/PA', 'client': 'optional',
        'about': 'Referral, co-delivery or reseller terms with a partner.', 'hint': LEGAL_HINT,
        'fields': [ISSUED_ON, OWNERS, *party_fields('Partner', contact=False),
                   field('partnership_type', 'Type of partnership', 'select', True, default='REFERRAL', options=[(k, n) for k, n, _ in texts.PARTNERSHIP_TYPES]),
                   field('purpose', 'They will work together to...', 'textarea', True, default="offer UniPact's student talent services to the Partner's clients"),
                   field('unipact_does', 'UniPact will...', 'textarea', True,
                         default='deliver projects through verified student talent; provide quotations within 3 working days; keep the Partner updated on referred clients'),
                   field('partner_does', 'The Partner will...', 'textarea', True, default='introduce suitable clients; promote UniPact to its network'),
                   field('share_percent', "Partner's share (%)", required=True, default='10'), field('share_months', 'For how many months', required=True, default='12'),
                   field('share_notes', 'Other sharing terms', 'textarea', hint='For co-delivery or reseller: the split per project.'),
                   field('term_months', 'Agreement runs for (months)', required=True, default='12'), *THEIR_SIGNER, *SIGNER],
        'render': _render_partnership,
    },
    'LOI': {
        'title': 'Letter of intent', 'group': AGREEMENTS, 'series': 'UNIPACT/LOI', 'client': 'optional',
        'about': 'Records that two sides intend to work together. Not binding.', 'hint': LEGAL_HINT,
        'fields': [ISSUED_ON, field('title', 'Name of the initiative', required=True, placeholder='Talent Pool Initiative'), *party_fields('Organisation', contact=False),
                   field('purpose', 'Purpose', 'textarea', True), field('scope', 'Scope of the collaboration', 'list', True, hint='One per line.'),
                   field('party_provides', 'What they intend to provide', 'list', True, hint='One per line.'),
                   field('unipact_provides', 'What UniPact intends to provide', 'list', True, hint='One per line.',
                         default='Platform access, training and coordination\nReport at the end of each semester covering participants, hours, projects and income'),
                   field('term_months', 'In place for (months)', required=True, default='12'), *THEIR_SIGNER, *SIGNER],
        'render': _render_loi,
    },
    'MOU': {
        'title': 'Memorandum of understanding', 'group': AGREEMENTS, 'series': 'UNIPACT/MOU', 'client': 'optional',
        'about': 'The terms of a collaboration, usually after a letter of intent.',
        'hint': 'Universities often need their own MoU format. ' + LEGAL_HINT,
        'fields': [ISSUED_ON, OWNERS, *party_fields('Organisation', contact=False), field('loi_reference', 'Letter of intent ref.'),
                   field('loi_date', 'Letter of intent date', 'date'),
                   field('objectives', 'Objectives', 'list', True, hint='One per line.', default='Give students paid, real-world project experience'),
                   field('areas', 'Areas of collaboration', 'list', True, hint='One per line.', default='Talent pool and project matching\nWorkshops and training'),
                   field('party_does', "Their responsibilities", 'list', True, hint='One per line.'),
                   field('unipact_does', "UniPact's responsibilities", 'list', True, hint='One per line.',
                         default='Give participants access to the UniPact platform\nRun training and coordinate projects'),
                   field('report_period', 'UniPact reports every', required=True, default='semester'),
                   field('financial_notes', 'Other financial arrangements', 'textarea', placeholder='Pilot: provided at no cost for one semester.'),
                   field('party_coordinator', 'Their coordinator', required=True, placeholder='Name, position, email, phone'),
                   field('unipact_coordinator', "UniPact's coordinator", required=True, placeholder='Name, position, email, phone'),
                   field('meeting_period', 'They meet at least', required=True, default='once a semester'),
                   field('term_years', 'Lasts (years)', required=True, default='2'), field('notice_months', 'Notice to end it (months)', required=True, default='3'),
                   *THEIR_SIGNER, *SIGNER],
        'render': _render_mou,
    },
    'LETTER': {
        'title': 'Letter', 'group': AGREEMENTS, 'series': 'UNIPACT/LTR', 'client': 'optional',
        'about': "A letter in UniPact's format.",
        'fields': [ISSUED_ON, field('party_attention', 'Recipient name and designation'), field('party_name', 'Organisation', required=True),
                   field('party_address', 'Address', 'textarea'), field('party_email', 'Email to send it to'),
                   field('subject', 'Subject', required=True), field('salutation', 'Dear...', placeholder='Puan Siti'),
                   field('body', 'Letter', 'textarea', True, default=texts.LETTER_BODY, hint='Leave an empty line between paragraphs.', rows=14),
                   field('signer_name', 'Signed by', required=True), field('signer_position', 'Their designation')],
        'render': _render_letter,
    },
}


def schema():
    """The kinds as the admin hub needs them to draw the forms."""
    return [{'kind': key, **{name: spec[name] for name in ('title', 'group', 'about', 'client', 'fields')},
             'hint': spec.get('hint', ''), 'project': bool(spec.get('project'))} for key, spec in KINDS.items()]


# ------------------------------------------------------------------
# Writing one
# ------------------------------------------------------------------

def compose(kind, data, company=None, campaign=None):
    """Check the form and work out the rest. Returns (everything to print, amount or None)."""
    spec = KINDS[kind]
    if spec['client'] == 'required' and company is None:
        raise ValidationError({'company_id': ['Choose the client.']})
    cleaned = clean(kind, data)
    amount = spec['prepare'](cleaned, company, campaign) if 'prepare' in spec else None
    return cleaned, amount


def render(kind, number, data, stamp=''):
    title, story = KINDS[kind]['render'](number, data)
    return pdf.build(f'{title} {number}', story, stamp)


def render_issued(document):
    with issuer.printed_as(document.issuer):
        return render(document.kind, document.number, document.data, 'CANCELLED' if document.cancelled_at else '')


def issue(kind, data, user, company=None, campaign=None):
    """Number the document and keep it."""
    with db_transaction.atomic():
        cleaned, amount = compose(kind, data, company, campaign)
        number = next_number(KINDS[kind]['series'])
        render(kind, number, cleaned)  # a document that can't be drawn must not use up a number
        return IssuedDocument.objects.create(
            kind=kind, number=number, company=company, campaign=campaign, party_name=cleaned['party_name'], amount=amount,
            data=cleaned, issuer=issuer.current(), issued_on=date.fromisoformat(cleaned['issued_on']), created_by=user)
