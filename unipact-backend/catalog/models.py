from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from campaigns.models import Campaign


class SiteSetting(models.Model):
    """A setting an admin has changed. See site_settings.py for the list and the defaults."""
    key = models.CharField(max_length=60, unique=True)
    value = models.JSONField()
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')

    def __str__(self):
        return self.key


class Package(models.Model):
    """Something UniPact sells: a monthly package, an hourly service, a single job or an add-on.

    Prices start from either side. With a talent rate, the client pays that plus UniPact's percentage; with a
    client price typed in, that is what they pay, and the talent rate is worked back from it unless given too.
    Projects and quotations keep their own copy, so editing or deleting one never changes them."""

    class Unit(models.TextChoices):
        JOB = 'JOB', 'each'
        HOUR = 'HOUR', 'per hour'
        MONTH = 'MONTH', 'per month'
        PERCENT = 'PERCENT', '% of the order (add-ons)'

    CATEGORIES = [(c.value, c.label) for c in (Campaign.Type.DIGITAL_MARKETING, Campaign.Type.SOFTWARE_DEVELOPMENT)]

    name = models.CharField(max_length=120)
    group = models.CharField(max_length=80)  # the heading it is listed under
    category = models.CharField(max_length=30, choices=CATEGORIES)
    summary = models.CharField(max_length=255, blank=True)
    is_addon = models.BooleanField(default=False)

    unit = models.CharField(max_length=10, choices=Unit.choices, default=Unit.JOB)
    # For PERCENT these hold the percentage. `_max` makes it a range, "RM112 to 126". No price at all = "ask us".
    talent_rate = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    talent_rate_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    client_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    markup_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])

    # One per line
    included = models.TextField(blank=True)
    excluded = models.TextField(blank=True)
    client_needs = models.TextField(blank=True)  # what UniPact needs from the client to start
    questions = models.TextField(blank=True)  # asked on the project form
    delivery = models.CharField(max_length=255, blank=True)
    revisions = models.PositiveSmallIntegerField(null=True, blank=True)
    skills = models.JSONField(default=list, blank=True)

    is_active = models.BooleanField(default=True)
    show_to_clients = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['is_addon', 'sort_order', 'id']

    def __str__(self):
        return self.name
