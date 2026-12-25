"""Bank-transfer invoices for project fees: issue them, render them as PDF and mark them paid."""
from datetime import timedelta
from decimal import Decimal

from django.db import transaction as db_transaction
from django.utils import timezone

from catalog import site_settings
from . import issuer, pdf
from .models import Invoice
from .numbering import QUOTATIONS_AND_INVOICES, next_number

ZERO = Decimal('0')


def invoicing_enabled():
    """Invoices go out automatically only once UniPact's bank details are configured."""
    details = issuer.current()
    return bool(details['bank_name'] and details['bank_account_name'] and details['bank_account_number'])


def open_invoice(campaign):
    return campaign.invoices.filter(status=Invoice.Status.ISSUED).first()


def accepted_quotation(campaign):
    return campaign.quotations.filter(status='ACCEPTED').order_by('-responded_at').first()


def client_details(company):
    """The client as printed on documents: name, registration line, address and who to contact."""
    registration = ''
    if company.org_type == company.OrgType.CLUB:
        registration = company.university
    elif company.registration_number:
        registration = f"{'Reg. No.' if company.org_type == company.OrgType.NGO else 'Company No.'} {company.registration_number}"
    contact = ' / '.join(c for c in (company.contact_phone, company.user.email) if c)
    return {'name': company.company_name, 'registration': registration, 'address': company.address,
            'attention': ', '.join(part for part in (company.contact_name, contact) if part)}


def _line(description, price):
    return {'description': description[:200], 'details': '', 'quantity': '1', 'unit_price': str(price)}


def _what_is_invoiced(campaign, amount, milestone):
    """(priced lines, discount, already paid towards them): the lines less the other two come to `amount`."""
    from campaigns.billing import milestone_fees
    from campaigns.models import Campaign

    settled = list(campaign.invoices.filter(status=Invoice.Status.PAID).select_related('milestone'))
    discount = ZERO
    if campaign.payment_structure == Campaign.PaymentStructure.MILESTONE and milestone:
        # Every milestone up to this one that no earlier invoice covered
        done = max((i.milestone.step_number for i in settled if i.milestone), default=0)
        lines = [_line(f'Milestone {m.step_number}: {m.title}', fee) for m, fee in milestone_fees(campaign)
                 if done < m.step_number <= milestone.step_number]
        gross = pdf.items_total(lines)
    else:
        quotation = accepted_quotation(campaign)
        gross = campaign.budget - sum((i.gross for i in settled), ZERO)
        if quotation and quotation.total == gross:
            lines, discount = quotation.line_items, quotation.discount
        else:
            lines = [_line(f'Project fee: {campaign.title}', gross)]
    if not lines or gross < amount:
        return [_line(f'Project fee: {campaign.title}', amount)], ZERO, ZERO
    return lines, discount, gross - amount


def issue_project_invoice(campaign, amount, description='', milestone=None):
    """Return (invoice, created). The open invoice is reused while it is for the same amount, so asking
    again doesn't send a second one; a different amount (after a part payment) replaces it."""
    from campaigns.models import Campaign

    with db_transaction.atomic():
        # Locking the project serialises two clicks arriving together, so only one invoice is created
        campaign = Campaign.objects.select_for_update().get(pk=campaign.pk)
        settle_invoices(campaign)  # one the client has already covered is paid, not replaced
        current = list(Invoice.objects.filter(campaign=campaign, status=Invoice.Status.ISSUED))
        for invoice in current:
            if invoice.amount == amount:
                return invoice, False
        Invoice.objects.filter(pk__in=[i.pk for i in current]).update(status=Invoice.Status.VOID)

        details = issuer.current()
        company, client, quotation = campaign.company, client_details(campaign.company), accepted_quotation(campaign)
        lines, discount, paid_in_advance = _what_is_invoiced(campaign, amount, milestone)
        invoice = Invoice.objects.create(
            number=next_number(QUOTATIONS_AND_INVOICES),
            company=company,
            campaign=campaign,
            amount=amount,
            due_date=timezone.localdate() + timedelta(days=site_settings.get('invoice_due_days')),
            bill_to_name=company.company_name,
            bill_to_email=company.user.email,
            bill_to_registration=client['registration'],
            bill_to_address=client['address'],
            bill_to_attention=client['attention'],
            project_title=campaign.title,
            service_fee_percent=campaign.resolved_fee_percent(),
            issuer=details,
            bank_name=details['bank_name'],
            bank_account_name=details['bank_account_name'],
            bank_account_number=details['bank_account_number'],
            quotation_number=quotation.number if quotation else '',
            po_number=quotation.po_number if quotation else '',
            description=description[:255],
            milestone=milestone,
            line_items=lines,
            discount=discount,
            paid_in_advance=paid_in_advance,
        )
    return invoice, True


def request_bank_transfer(campaign, outstanding, description='', milestone=None):
    """The client chose to pay by bank transfer. Email them an invoice now if UniPact's bank details are
    set up; otherwise ask the admins to invoice by hand, as before. Returns the invoice or None."""
    from campaigns.billing import current_milestone
    from campaigns.models import Campaign
    from unipact_backend import notifications

    if not invoicing_enabled():
        notifications.project_fee_due(campaign, outstanding)
        return None

    if milestone is None and campaign.payment_structure == Campaign.PaymentStructure.MILESTONE:
        milestone = current_milestone(campaign)
        if milestone and not description:
            description = f'Milestone {milestone.step_number}: {milestone.title}'
    invoice, created = issue_project_invoice(campaign, outstanding, description, milestone)
    if created:
        notifications.project_invoice(invoice, render_invoice_pdf(invoice))
        notifications.project_invoice_sent(invoice)
    return invoice


def settle_invoices(campaign):
    """Mark the project's open invoices paid once the money covers them, however it arrived. A milestone's
    invoice is settled when that milestone is paid, not only when the whole project is."""
    from campaigns.utils import paid_project_fees

    paid = paid_project_fees(campaign)
    settled_before = sum((i.gross for i in campaign.invoices.filter(status=Invoice.Status.PAID)), ZERO)
    covered = [i.pk for i in campaign.invoices.filter(status=Invoice.Status.ISSUED)
               if paid >= campaign.budget or paid >= settled_before + i.gross]
    return Invoice.objects.filter(pk__in=covered).update(status=Invoice.Status.PAID, paid_at=timezone.now())


def render_invoice_pdf(invoice):
    with issuer.printed_as(invoice.issuer):
        return _draw(invoice)


def _draw(invoice):
    issued = timezone.localtime(invoice.issued_at).date()
    days = (invoice.due_date - issued).days
    lines = invoice.line_items or [_line(
        f'Project fee: {invoice.project_title}' + (f' ({invoice.description})' if invoice.description else ''), invoice.amount)]
    state = ''
    if invoice.status == Invoice.Status.PAID and invoice.paid_at:
        state = f'PAID {pdf.long_date(invoice.paid_at)}'
    elif invoice.status == Invoice.Status.VOID:
        state = 'Replaced by a newer invoice'

    rows = [('Subtotal', pdf.items_total(lines))]
    if invoice.discount:
        rows.append(('Discount', -invoice.discount))
    if invoice.paid_in_advance:
        rows.append(('Less: paid in advance', -invoice.paid_in_advance))
    notes = [
        f'This invoice covers {invoice.description}. Each later milestone is invoiced before work on it starts.' if invoice.description
        else 'This invoice covers the project fee. Anything outside the agreed scope is quoted and invoiced separately.',
        'Work starts once the payment is received, and we email you an official receipt.',
    ]

    story = [
        *pdf.header('INVOICE', [
            ('Invoice No', invoice.number), ('Date', pdf.long_date(issued)), ('Payment terms', f'{days} days' if days > 0 else 'C.O.D.'),
            ('Due date', pdf.long_date(invoice.due_date)), ('Quotation', invoice.quotation_number), ('Your PO', invoice.po_number),
            ('Status', state)]),
        *pdf.side_by_side(pdf.unipact_party('FROM'), pdf.client_party('BILL TO', {
            'name': invoice.bill_to_name, 'registration': invoice.bill_to_registration, 'address': invoice.bill_to_address,
            'attention': invoice.bill_to_attention or invoice.bill_to_email})),
        *pdf.project_line(invoice.project_title),
        *pdf.items_table(lines),
        *pdf.totals([*rows, ('Total due (RM)', invoice.amount)], strong='Total due (RM)'),
        *pdf.section('NOTES'), *pdf.bullets(notes),
        *pdf.payment_block(invoice.bank_name, invoice.bank_account_name, invoice.bank_account_number),
    ]
    return pdf.build(f'Invoice {invoice.number}', story)
