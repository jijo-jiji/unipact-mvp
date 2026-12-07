from urllib.parse import quote

from django.conf import settings
from django.core.validators import MaxLengthValidator
from django.db import models

MESSAGE_MAX = 2000


def whatsapp_digits(phone):
    """International digits only; a Malaysian number written with a leading 0 gets the country code."""
    digits = ''.join(ch for ch in (phone or '') if ch.isdigit())
    if digits.startswith('0'):
        digits = '6' + digits
    return digits


class OutreachItem(models.Model):
    """One WhatsApp message prepared in the founders' vault for a co-founder to send by hand.
    The vault is the source of truth: it pushes these, and pulls back what was sent or stopped."""

    class Kind(models.TextChoices):
        LEAD = 'LEAD', 'Lead'
        PARTNER = 'PARTNER', 'Partner'

    class Owner(models.TextChoices):
        AZIZI = 'AZIZI', 'Azizi'
        AKIF = 'AKIF', 'Akif'
        NAQIIB = 'NAQIIB', 'Naqiib'

    class Channel(models.TextChoices):
        WHATSAPP = 'WHATSAPP', 'WhatsApp'

    class Status(models.TextChoices):
        OPEN = 'OPEN', 'To send'
        SENT = 'SENT', 'Sent'
        STOPPED = 'STOPPED', 'Stopped'
        WITHDRAWN = 'WITHDRAWN', 'Withdrawn'

    key = models.CharField(max_length=80, unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    company = models.CharField(max_length=200)
    note_path = models.CharField(max_length=300)
    owner = models.CharField(max_length=10, choices=Owner.choices)
    day = models.PositiveSmallIntegerField(null=True, blank=True)
    offer = models.CharField(max_length=60, blank=True)
    channel = models.CharField(max_length=10, choices=Channel.choices, default=Channel.WHATSAPP)
    phone = models.CharField(max_length=20, blank=True)
    link = models.URLField(max_length=500, blank=True)
    message = models.TextField(validators=[MaxLengthValidator(MESSAGE_MAX)])
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    stopped_at = models.DateTimeField(null=True, blank=True)
    acted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name='outreach_actions')
    note = models.TextField(blank=True, validators=[MaxLengthValidator(1000)])
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['owner', 'day', 'created_at']

    def __str__(self):
        return f'{self.company} ({self.get_owner_display()}, {self.get_status_display()})'

    @property
    def wa_url(self):
        digits = whatsapp_digits(self.phone)
        if digits:
            return f'https://wa.me/{digits}?text={quote(self.message, safe="")}'
        return self.link
