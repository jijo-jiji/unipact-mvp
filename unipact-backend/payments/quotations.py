"""Quotations: UniPact's price for a project, agreed after meeting the client and before students are matched.

Accepting one fixes the project fee, the milestone plan and how the project is invoiced (one payment, or
milestone by milestone). The client may record their purchase order (PO) number, which then appears on
every invoice for the project.
"""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction as db_transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from catalog import site_settings
from . import issuer, pdf
from .models import Quotation
from .numbering import QUOTATIONS_AND_INVOICES, next_number

CENT = Decimal('0.01')


def _decimal(value, field, minimum=Decimal('0')):
    try:
        number = Decimal(str(value).replace(',', '').strip())
    except (InvalidOperation, AttributeError):
        raise ValidationError({field: ['Enter a number, e.g. 1500.00.']})
    if not number.is_finite() or number < minimum or number != number.quantize(CENT):
        raise ValidationError({field: ['Enter a number with at most 2 decimal places.']})
    return number


def clean_line_items(items):
    """Returns (line items as stored, total)."""
    if not isinstance(items, list) or not items:
        raise ValidationError({'line_items': ['Add at least one line to the quotation.']})
    cleaned, total = [], Decimal('0')
    for item in items:
        description = str((item or {}).get('description', '')).strip()
        if not description:
            raise ValidationError({'line_items': ['Every line needs a description.']})
        quantity = _decimal(item.get('quantity', 1), 'line_items', Decimal('0.01'))
        unit_price = _decimal(item.get('unit_price'), 'line_items')
        cleaned.append({'description': description[:200], 'details': '\n'.join(pdf.lines_of(item.get('details')))[:2000],
                        'quantity': str(quantity), 'unit_price': str(unit_price)})
        total += (quantity * unit_price).quantize(CENT)
    if total <= 0:
        raise ValidationError({'line_items': ['The quotation total must be more than RM 0.']})
    return cleaned, total


def clean_discount(value, subtotal):
    discount = _decimal(value, 'discount') if str(value or '').strip() else Decimal('0')
    if discount >= subtotal:
        raise ValidationError({'discount': ['The discount must be less than the total.']})
    return discount


def clean_talent_rates(items, quotation):
    """(each line's talent rate, what the talent are paid in all). A line without a rate gets the one its
    price works back to at UniPact's percentage. A discount comes out of UniPact's share, not the talent's."""
    from catalog import pricing

    markup, rates, pay = site_settings.markup_percent(), [], Decimal('0')
    for sent, line in zip(items, quotation.line_items):
        given = str((sent or {}).get('talent_rate') or '').strip()
        rate = _decimal(given, 'line_items') if given else pricing.talent_rate(Decimal(line['unit_price']), markup)
        rates.append(str(rate))
        pay += (Decimal(line['quantity']) * rate).quantize(CENT)
    if pay > quotation.total:
        raise ValidationError({'line_items': [
            f'The talent would be paid RM {pay:,.2f}, more than the RM {quotation.total:,.2f} the client pays. Raise the price or lower the discount.']})
    return rates, pay


def clean_milestones(terms, milestones):
    if terms != Quotation.Terms.MILESTONES:
        return []
    if not isinstance(milestones, list) or len(milestones) < 2:
        raise ValidationError({'milestones': ['Paying by milestone needs at least two milestones.']})
    cleaned = []
    for i, m in enumerate(milestones, start=1):
        title = str((m or {}).get('title', '')).strip() or f'Milestone {i}'
        percentage = _decimal(m.get('percentage'), 'milestones', Decimal('0.01'))
        cleaned.append({'title': title[:200], 'percentage': str(percentage)})
    if sum(Decimal(m['percentage']) for m in cleaned) != 100:
        raise ValidationError({'milestones': ['Milestone percentages must add up to 100.']})
    return cleaned


def package_revisions(campaign):
    """The rounds of revisions the project's packages include, or the usual number for anything else."""
    rounds = [line['revisions'] for line in campaign.package_lines if line.get('revisions') is not None and not line.get('is_addon')]
    return max(rounds) if rounds else site_settings.get('free_revisions')


def revision_rounds(campaign):
    """What each milestone gets: the number the client's accepted quotation was sent with, if there is one."""
    accepted = campaign.quotations.filter(status=Quotation.Status.ACCEPTED, revisions__isnull=False).order_by('-responded_at').first()
    return accepted.revisions if accepted else package_revisions(campaign)


def with_rounds(terms, rounds):
    return [term.replace('{revisions}', f"{rounds} round{'' if rounds == 1 else 's'}") for term in terms]


def todays_terms(rounds):
    return with_rounds(site_settings.get('quotation_terms'), rounds)


def send(quotation):
    """Number the quotation, replace any earlier one still open, and email it to the client."""
    from unipact_backend import notifications

    with db_transaction.atomic():
        quotation.campaign.quotations.exclude(pk=quotation.pk).filter(
            status__in=[Quotation.Status.SENT, Quotation.Status.CHANGES_REQUESTED, Quotation.Status.DRAFT],
        ).update(status=Quotation.Status.SUPERSEDED)
        quotation.status = Quotation.Status.SENT
        quotation.sent_at = timezone.now()
        if not quotation.number:
            quotation.number = next_number(QUOTATIONS_AND_INVOICES)
        quotation.revisions = package_revisions(quotation.campaign)
        quotation.terms, quotation.issuer = '\n'.join(todays_terms(quotation.revisions)), issuer.current()
        quotation.save()
    notifications.quotation_sent(quotation, render_quotation_pdf(quotation))
    return quotation


def accept(quotation, user, accepted_name, po_number='', po_document=None):
    """The client agrees the price. The project fee, milestone plan and billing follow from it."""
    from campaigns.models import Campaign, Milestone
    from campaigns.utils import split_by_percent
    from unipact_backend import notifications

    with db_transaction.atomic():
        campaign = Campaign.objects.select_for_update().get(pk=quotation.campaign_id)
        quotation = Quotation.objects.select_for_update().get(pk=quotation.pk)
        if quotation.status != Quotation.Status.SENT:
            raise ValidationError({'error': 'This quotation is no longer open. Please use the latest one on your project page.'})
        if quotation.valid_until < timezone.localdate():
            raise ValidationError({'error': 'This quotation has expired. Ask UniPact to send you an updated one.'})
        if campaign.is_match_finalized:
            raise ValidationError({'error': 'This project has already started.'})

        quotation.status = Quotation.Status.ACCEPTED
        quotation.responded_at = timezone.now()
        quotation.accepted_by = user
        quotation.accepted_name = accepted_name[:150]
        quotation.po_number = (po_number or '').strip()[:60]
        if po_document:
            quotation.po_document = po_document
        quotation.save()

        campaign.budget = quotation.total
        campaign.payment_structure = (Campaign.PaymentStructure.MILESTONE if quotation.payment_terms == Quotation.Terms.MILESTONES
                                      else Campaign.PaymentStructure.UPFRONT)
        if quotation.talent_pay is not None:
            campaign.talent_pay, campaign.platform_fee_percent = quotation.talent_pay, None
        campaign.save(update_fields=['budget', 'payment_structure', 'talent_pay', 'platform_fee_percent'])
        max_revisions = revision_rounds(campaign)

        # The quotation's milestones become the plan; a one-payment quotation keeps a plan an admin set
        # up, or gets a single "Delivery" milestone
        plan = quotation.milestones or (
            [] if campaign.milestones.exists() else [{'title': 'Delivery', 'percentage': '100'}])
        if plan:
            percentages = [Decimal(m['percentage']) for m in plan]
            campaign.milestones.all().delete()
            for i, (m, pct, amount) in enumerate(zip(plan, percentages, split_by_percent(campaign.student_pool(), percentages)), start=1):
                Milestone.objects.create(campaign=campaign, step_number=i, title=m['title'], percentage=pct, amount=amount,
                                         max_revisions=max_revisions)
        else:
            from campaigns.utils import recompute_milestone_amounts
            recompute_milestone_amounts(campaign)

    notifications.quotation_answered(quotation)
    return quotation


def request_changes(quotation, user, message):
    from unipact_backend import notifications

    if quotation.status != Quotation.Status.SENT:
        raise ValidationError({'error': 'This quotation is no longer open.'})
    message = (message or '').strip()
    if not message:
        raise ValidationError({'change_request': ['Tell UniPact what you would like changed.']})
    quotation.status = Quotation.Status.CHANGES_REQUESTED
    quotation.responded_at = timezone.now()
    quotation.change_request = message[:2000]
    quotation.save(update_fields=['status', 'responded_at', 'change_request'])
    notifications.quotation_answered(quotation)
    return quotation


def default_valid_until():
    return timezone.localdate() + timedelta(days=site_settings.get('quotation_valid_days'))


# Printed on every quotation, from UniPact's quotation template
def payment_schedule(quotation):
    """[(what is paid for, amount)]"""
    from campaigns.utils import split_by_percent

    if quotation.payment_terms != Quotation.Terms.MILESTONES:
        return [('Full payment', quotation.total)]
    amounts = split_by_percent(quotation.total, [Decimal(m['percentage']) for m in quotation.milestones])
    return [(m['title'], amount) for m, amount in zip(quotation.milestones, amounts)]


def terms_of(quotation):
    """The terms it was sent with. A draft shows today's; one sent before they were kept had the original ones."""
    if quotation.status == Quotation.Status.DRAFT:
        return todays_terms(package_revisions(quotation.campaign))
    return pdf.lines_of(quotation.terms) or with_rounds(site_settings.QUOTATION_TERMS, 2)


def render_quotation_pdf(quotation):
    with issuer.printed_as(issuer.current() if quotation.status == Quotation.Status.DRAFT else quotation.issuer):
        return _draw(quotation)


def _draw(quotation):
    from .invoices import client_details

    company = quotation.campaign.company
    accepted = quotation.status == Quotation.Status.ACCEPTED

    rows = [('Subtotal', quotation.total + quotation.discount)]
    if quotation.discount:
        rows.append(('Discount', -quotation.discount))
    story = [
        *pdf.header('QUOTATION', [
            ('Quotation No', quotation.number or 'Draft'), ('Date', pdf.long_date(quotation.sent_at or quotation.created_at)),
            ('Valid until', pdf.long_date(quotation.valid_until)), ('Prepared by', quotation.prepared_by)]),
        *pdf.side_by_side(pdf.unipact_party('FROM'), pdf.client_party('QUOTE TO', client_details(company))),
        *pdf.project_line(quotation.campaign.title),
        *pdf.items_table(quotation.line_items),
        *pdf.totals([*rows, ('Total (RM)', quotation.total)], strong='Total (RM)'),
        *pdf.section('PAYMENT SCHEDULE'),
        pdf.grid(['NO.', 'MILESTONE / DELIVERABLE', 'AMOUNT (RM)', 'WHEN PAYABLE'],
                 [[str(i), title, pdf.amount(amount), 'Before work on it starts']
                  for i, (title, amount) in enumerate(payment_schedule(quotation), start=1)],
                 [600, 4946, 1400, 2800], right=(2,)),
    ]
    included, excluded = pdf.lines_of(quotation.included), pdf.lines_of(quotation.excluded)
    if included or excluded or quotation.scope_notes:
        story += pdf.section('SCOPE')
        if included:
            story += [pdf.p('Included:', pdf.NAME), *pdf.bullets(included)]
        if excluded:
            story += [pdf.p('Not included:', pdf.NAME), *pdf.bullets(excluded)]
        if quotation.scope_notes:
            story += [pdf.Spacer(1, 2), pdf.p(quotation.scope_notes)]
    needs = pdf.lines_of(quotation.client_needs)
    if needs:
        story += [*pdf.section('WHAT WE NEED FROM YOU TO START'), *pdf.bullets(needs)]
    if quotation.delivery:
        story += [*pdf.section('DELIVERY'), pdf.p(quotation.delivery)]
    story += [
        *pdf.section('TERMS'), *pdf.bullets(terms_of(quotation)),
        *pdf.section('ACCEPTANCE', needs=190), pdf.p('We accept this quotation and the terms above. Please proceed.'),
        *pdf.signatures(
            pdf.signature('ACCEPTED BY CLIENT', name=quotation.accepted_name, organisation=company.company_name,
                          signed_on=pdf.long_date(quotation.responded_at) if accepted else '',
                          note='Accepted online at app.unipact.my' if accepted else 'Signature'),
            pdf.signature('FOR UNIPACT', name=quotation.prepared_by, organisation=settings.INVOICE_ISSUER_NAME)),
    ]
    return pdf.build(f'Quotation {quotation.number}', story, stamp='' if quotation.number else 'DRAFT')
