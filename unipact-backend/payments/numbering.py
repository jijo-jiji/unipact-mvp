"""Document numbers in the style of UniPact's templates: UP-2026-101, UP-RC-2026-001, UNIPACT/REM/2026/001.

Quotations and invoices share the UP series, as they always have on paper. Each series restarts every year.
"""
from django.conf import settings
from django.db import transaction as db_transaction
from django.utils import timezone

from .models import DocumentCounter

QUOTATIONS_AND_INVOICES = 'UP'
RECEIPTS = 'UP-RC'


def next_number(series):
    year = timezone.localdate().year
    with db_transaction.atomic():
        first = settings.DOCUMENT_NUMBER_STARTS.get(f'{series}-{year}', 1)
        DocumentCounter.objects.get_or_create(series=series, year=year, defaults={'last': first - 1})
        # Locked, so two documents issued at the same moment can't share a number
        counter = DocumentCounter.objects.select_for_update().get(series=series, year=year)
        counter.last = max(counter.last + 1, first)
        counter.save(update_fields=['last'])
    return f'{series}/{year}/{counter.last:03d}' if '/' in series else f'{series}-{year}-{counter.last:03d}'


def filename(number):
    return f"{number.replace('/', '-')}.pdf"
