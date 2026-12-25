"""UniPact's own details as printed on documents: address, contact and bank account, from the admin settings.

PDFs are drawn again on every download, so a quotation, invoice or agreement keeps a copy of the details it
was issued with. A later change of address or bank never alters a document someone already has."""
from contextlib import contextmanager
from contextvars import ContextVar

from catalog import site_settings

KEYS = ('company_address', 'contact_email', 'contact_phone', 'bank_name', 'bank_account_name', 'bank_account_number')

_printed_as = ContextVar('issuer_details', default=None)


def current():
    changed = site_settings.stored()
    return {key: changed.get(key, site_settings.default(key)) for key in KEYS}


def details():
    """The details to print: the document's own copy while one is being drawn, otherwise today's."""
    return _printed_as.get() or current()


@contextmanager
def printed_as(snapshot):
    """Draw with a document's own copy. One issued before copies were kept used the server's original details."""
    token = _printed_as.set(snapshot or {key: site_settings.default(key) for key in KEYS})
    try:
        yield
    finally:
        _printed_as.reset(token)
