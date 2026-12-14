"""A client's account with UniPact: every invoice, payment and credit note, and what is still owed.

The statement of account and the payment reminder are both drawn from this, so they always agree.
"""
from datetime import date
from decimal import Decimal

from django.utils import timezone

from .models import Invoice, IssuedDocument, Transaction
from .receipts import METHODS

ZERO = Decimal('0')
# How old the unpaid part is, in days past its due date: (up to this many days, key)
AGES = [(0, 'current'), (30, 'days_30'), (60, 'days_60'), (90, 'days_90'), (None, 'older')]


def _day(value):
    return timezone.localtime(value).date()


def _entry(day, document, reference, description, debit=ZERO, credit=ZERO, due=None):
    return {'date': day, 'document': document, 'reference': reference, 'description': description,
            'debit': debit, 'credit': credit, 'due': due or day}


def ledger(company, until=None):
    """Every entry on the client's account up to `until`, oldest first."""
    entries = []
    invoices = list(Invoice.objects.filter(company=company).exclude(status=Invoice.Status.VOID))
    invoiced = {}
    for invoice in invoices:
        invoiced[invoice.campaign_id] = invoiced.get(invoice.campaign_id, ZERO) + invoice.gross
        what = f'{invoice.project_title} ({invoice.description})' if invoice.description else invoice.project_title
        entries.append(_entry(_day(invoice.issued_at), 'Invoice', invoice.number, what, debit=invoice.gross, due=invoice.due_date))

    payments = list(Transaction.objects.filter(
        company=company, transaction_type=Transaction.Type.PROJECT_FEE, status=Transaction.Status.SUCCESS,
        is_test=False, provider__in=METHODS,
    ).select_related('related_campaign').order_by('created_at'))
    paid = {}
    for tx in payments:
        paid[tx.related_campaign_id] = paid.get(tx.related_campaign_id, ZERO) + tx.amount
        entries.append(_entry(_day(tx.paid_at or tx.created_at), 'Receipt', tx.receipt_number or f'TX-{tx.id}', 'Payment received', credit=tx.amount))

    # Project fees paid online without an invoice: show the charge too, or the client would look overpaid
    for campaign_id, total in paid.items():
        extra = total - invoiced.get(campaign_id, ZERO)
        for tx in reversed([t for t in payments if t.related_campaign_id == campaign_id]):
            if extra <= 0:
                break
            part = min(extra, tx.amount)
            title = tx.related_campaign.title if tx.related_campaign else 'Project'
            entries.append(_entry(_day(tx.paid_at or tx.created_at), 'Project fee', '', title, debit=part))
            extra -= part

    for note in IssuedDocument.objects.filter(kind='CREDIT_NOTE', company=company, cancelled_at__isnull=True):
        entries.append(_entry(note.issued_on, 'Credit note', note.number, note.data.get('reason', '')[:120], credit=note.amount))
        if note.data.get('settlement') == 'REFUNDED' and note.data.get('settled_on'):
            entries.append(_entry(date.fromisoformat(note.data['settled_on']), 'Refund', note.number, 'Refunded to the client', debit=note.amount))

    entries = [e for e in entries if until is None or e['date'] <= until]
    return sorted(entries, key=lambda e: (e['date'], e['credit'] > 0))


def unpaid(entries):
    """[(entry, amount still owed)]: money received settles the oldest charges first."""
    money = sum((e['credit'] for e in entries), ZERO)
    owed = []
    for entry in (e for e in entries if e['debit'] > 0):
        covered = min(money, entry['debit'])
        money -= covered
        if entry['debit'] > covered:
            owed.append((entry, entry['debit'] - covered))
    return owed


def statement(company, start, end):
    """What the statement of account prints, ready to be stored as JSON."""
    entries = ledger(company, until=end)
    balance = sum((e['debit'] - e['credit'] for e in entries if e['date'] < start), ZERO)
    rows = [{'date': start.isoformat(), 'document': 'Balance b/f', 'reference': '', 'description': '', 'debit': '', 'credit': '', 'balance': str(balance)}]
    for e in entries:
        if e['date'] < start:
            continue
        balance += e['debit'] - e['credit']
        rows.append({'date': e['date'].isoformat(), 'document': e['document'], 'reference': e['reference'], 'description': e['description'],
                     'debit': str(e['debit']) if e['debit'] else '', 'credit': str(e['credit']) if e['credit'] else '', 'balance': str(balance)})
    ageing = {key: ZERO for _, key in AGES}
    for entry, amount in unpaid(entries):
        late = (end - entry['due']).days
        ageing[next(key for limit, key in AGES if limit is None or late <= limit)] += amount
    if balance < 0:
        ageing['current'] = balance  # the client is in credit
    return {'rows': rows, 'ageing': {key: str(value) for key, value in ageing.items()}, 'total': str(balance)}


def overdue_invoices(company, on=None):
    """The client's invoices past their due date, with the part still unpaid."""
    on = on or timezone.localdate()
    return [{'number': e['reference'], 'issued': e['date'].isoformat(), 'due': e['due'].isoformat(), 'days': (on - e['due']).days,
             'amount': str(amount), 'project': e['description']}
            for e, amount in unpaid(ledger(company)) if e['document'] == 'Invoice' and e['due'] < on]
