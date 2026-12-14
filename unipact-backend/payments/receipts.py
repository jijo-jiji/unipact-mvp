"""Official receipts: one for every client payment UniPact really received."""
from decimal import Decimal

from django.conf import settings
from django.db import transaction as db_transaction

from . import pdf
from .models import Transaction
from .numbering import RECEIPTS, next_number

METHODS = {Transaction.Provider.MANUAL: 'Bank transfer', Transaction.Provider.TOYYIBPAY: 'FPX online banking'}


def has_receipt(tx):
    """Sandbox and demo payments never get one: no money was received."""
    return (tx.status == Transaction.Status.SUCCESS and tx.transaction_type == Transaction.Type.PROJECT_FEE
            and not tx.is_test and tx.provider in METHODS)


def ensure_number(tx):
    if not tx.receipt_number:
        with db_transaction.atomic():
            locked = Transaction.objects.select_for_update().get(pk=tx.pk)
            if not locked.receipt_number:
                locked.receipt_number = next_number(RECEIPTS)
                locked.save(update_fields=['receipt_number'])
        tx.receipt_number = locked.receipt_number
    return tx.receipt_number


def invoice_paid_by(tx):
    """The invoice that was open when this payment arrived, or None (e.g. paid by FPX without one)."""
    if not tx.related_campaign_id:
        return None
    invoice = tx.related_campaign.invoices.filter(issued_at__lte=tx.created_at).order_by('-issued_at', '-pk').first()
    if invoice and invoice.paid_at and invoice.paid_at < tx.created_at:
        return None
    return invoice


def _balance(tx, invoice):
    """(what was owed, what is still owed after this payment), as it stood when the payment arrived."""
    payments = Transaction.objects.filter(related_campaign=tx.related_campaign, transaction_type=tx.transaction_type,
                                          status=Transaction.Status.SUCCESS, pk__lte=tx.pk)
    owed = tx.related_campaign.budget
    if invoice:
        owed, payments = invoice.amount, payments.filter(created_at__gte=invoice.issued_at)
    return owed, max(owed - sum((p.amount for p in payments), Decimal('0')), Decimal('0'))


def render_receipt_pdf(tx):
    from .invoices import client_details

    number, invoice, campaign = ensure_number(tx), invoice_paid_by(tx), tx.related_campaign
    received = tx.paid_at or tx.created_at
    described = campaign.title if campaign else 'Payment received'
    if invoice and invoice.description:
        described += f' ({invoice.description})'

    rows = [('Amount received', tx.amount)]
    if campaign:
        owed, balance = _balance(tx, invoice)
        rows = [('Invoice total' if invoice else 'Project fee', owed), *rows, ('Balance outstanding', balance)]

    story = [
        *pdf.header('OFFICIAL RECEIPT', [('Receipt No', number), ('Date', pdf.long_date(received)),
                                         ('For invoice', invoice.number if invoice else '')]),
        *pdf.side_by_side(pdf.unipact_party('ISSUED BY'), pdf.client_party('RECEIVED FROM', client_details(tx.company), attention=False)),
        pdf.grid(['NO.', 'INVOICE NO.', 'DESCRIPTION', 'AMOUNT (RM)'],
                 [['1', invoice.number if invoice else '-', described, pdf.amount(tx.amount)]], [600, 2000, 5146, 2000], right=(3,)),
        *pdf.totals(rows, strong='Amount received'),
        *pdf.section('PAYMENT DETAILS'),
        pdf.pair('Amount in words', pdf.ringgit_in_words(tx.amount)),
        pdf.p(f"Payment method: {METHODS.get(tx.provider, 'Bank transfer')}"),
        pdf.p(f"Transaction reference: {tx.reference or f'TX-{tx.id}'}"),
        pdf.p(f'Date received: {pdf.long_date(received)}'),
        pdf.Spacer(1, 5), pdf.p('Thank you for your payment.', pdf.SOFT),
        *pdf.section('RECEIVED BY'),
        pdf.p(f'For: {settings.INVOICE_ISSUER_NAME}'),
        pdf.p('Issued electronically by UniPact. No signature is needed.', pdf.SMALL),
    ]
    return pdf.build(f'Official receipt {number}', story)
