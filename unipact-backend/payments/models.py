from django.db import models
from users.models import CompanyProfile, StudentProfile
from campaigns.models import Campaign

class Subscription(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        PAST_DUE = 'PAST_DUE', 'Past Due'
        CANCELED = 'CANCELED', 'Canceled'

    company = models.ForeignKey(CompanyProfile, on_delete=models.CASCADE, related_name='subscriptions')
    plan_name = models.CharField(max_length=50, default='Pro Tier')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    auto_renew = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.company.company_name} - {self.plan_name}"

class Transaction(models.Model):
    class Type(models.TextChoices):
        FINDERS_FEE = 'FINDERS_FEE', 'Finders Fee'
        SUBSCRIPTION = 'SUBSCRIPTION', 'Subscription'
        PROJECT_FEE = 'PROJECT_FEE', 'Project Fee'

    class Status(models.TextChoices):
        SUCCESS = 'SUCCESS', 'Success'
        FAILED = 'FAILED', 'Failed'
        PENDING = 'PENDING', 'Pending'

    class Provider(models.TextChoices):
        MOCK = 'MOCK', 'Demo checkout'
        TOYYIBPAY = 'TOYYIBPAY', 'ToyyibPay (FPX)'
        MANUAL = 'MANUAL', 'Recorded by admin'

    company = models.ForeignKey(CompanyProfile, on_delete=models.CASCADE, related_name='transactions')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    transaction_type = models.CharField(max_length=20, choices=Type.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    stripe_payment_id = models.CharField(max_length=100, blank=True, null=True)
    # Bank/DuitNow reference for client payments an admin records by hand (offline or MANUAL billing)
    reference = models.CharField(max_length=100, blank=True)
    # UniPact's official receipt (UP-RC-2026-001), numbered the first time it is issued: see payments/receipts.py
    receipt_number = models.CharField(max_length=30, blank=True)
    # The client's bank transfer slip or screenshot, attached by the admin who recorded the payment
    receipt = models.FileField(upload_to='payment_receipts/', blank=True, null=True)
    related_campaign = models.ForeignKey(Campaign, on_delete=models.SET_NULL, null=True, blank=True, related_name='transactions')
    provider = models.CharField(max_length=20, choices=Provider.choices, blank=True)
    # The payment gateway's id for this payment (a ToyyibPay BillCode)
    provider_bill_code = models.CharField(max_length=40, blank=True, db_index=True)
    # Paid through the gateway's sandbox: no real money was received
    is_test = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['receipt_number'], condition=~models.Q(receipt_number=''), name='unique_receipt_number'),
        ]

    def __str__(self):
        return f"{self.transaction_type} - {self.amount} - {self.status}"


class Payout(models.Model):
    """
    Tracks milestone stipends disbursed to students upon campaign completion.
    In the managed escrow model, admins transfer funds directly to the student's Malaysian bank account
    and record the transaction reference.
    """
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Bank Details'
        PROCESSING = 'PROCESSING', 'Ready for Disbursement'
        PAID = 'PAID', 'Disbursed'
        FAILED = 'FAILED', 'Disbursement Failed'

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='payouts')
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='payouts')
    milestone = models.ForeignKey('campaigns.Milestone', on_delete=models.SET_NULL, null=True, blank=True, related_name='payouts')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)

    # Snapshot of bank details at time of payout processing
    bank_name = models.CharField(max_length=100, blank=True)
    bank_account_number = models.CharField(max_length=50, blank=True)
    bank_account_holder_name = models.CharField(max_length=255, blank=True)
    duitnow_id = models.CharField(max_length=50, blank=True)

    # Set when the student changes bank details after this payout was already approved for transfer;
    # the admin must confirm the new account with the student before recording the transfer.
    bank_details_changed_at = models.DateTimeField(null=True, blank=True)

    transfer_reference = models.CharField(max_length=100, blank=True, null=True)
    # Admins are emailed once when a payout nears its 7-working-day deadline
    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['campaign', 'student', 'milestone'],
                condition=models.Q(milestone__isnull=False),
                name='unique_payout_per_student_milestone',
            ),
        ]

    def __str__(self):
        return f"Payout RM {self.amount} to {self.student.full_name} ({self.status})"



class Invoice(models.Model):
    """A bank-transfer invoice for a project fee. What was printed is copied onto the row, so the PDF
    can be produced again later and still match the one the client received."""

    class Status(models.TextChoices):
        ISSUED = 'ISSUED', 'Awaiting payment'
        PAID = 'PAID', 'Paid'
        VOID = 'VOID', 'Replaced'

    number = models.CharField(max_length=30, unique=True, blank=True)
    company = models.ForeignKey(CompanyProfile, on_delete=models.PROTECT, related_name='invoices')
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, related_name='invoices')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ISSUED)
    issued_at = models.DateTimeField(auto_now_add=True)
    due_date = models.DateField()
    paid_at = models.DateTimeField(null=True, blank=True)

    bill_to_name = models.CharField(max_length=255)
    bill_to_email = models.EmailField()
    project_title = models.CharField(max_length=255)
    service_fee_percent = models.DecimalField(max_digits=5, decimal_places=2)
    issuer = models.JSONField(default=dict, blank=True)  # UniPact's details that day (payments/issuer.py)
    bank_name = models.CharField(max_length=100)
    bank_account_name = models.CharField(max_length=255)
    bank_account_number = models.CharField(max_length=50)
    # The client's purchase order, from the quotation they accepted, so their accounts team can match it
    po_number = models.CharField(max_length=60, blank=True)
    # What this invoice is for when it isn't the whole project, e.g. "Milestone 2: Design"
    description = models.CharField(max_length=255, blank=True)
    milestone = models.ForeignKey('campaigns.Milestone', on_delete=models.SET_NULL, null=True, blank=True, related_name='invoices')

    # The priced lines, as on the quotation. They add up to `amount` plus the discount and anything the
    # client had already paid. Empty on invoices issued before these were stored.
    line_items = models.JSONField(default=list, blank=True)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    paid_in_advance = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    quotation_number = models.CharField(max_length=30, blank=True)
    bill_to_registration = models.CharField(max_length=300, blank=True)
    bill_to_address = models.TextField(blank=True)
    bill_to_attention = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ['-issued_at']

    @property
    def gross(self):
        """The value of the work invoiced, before taking off what the client had already paid."""
        return self.amount + self.paid_in_advance

    def __str__(self):
        return f"{self.number} - RM {self.amount} - {self.status}"


class Quotation(models.Model):
    """UniPact's price for a project, agreed with the client after meeting them and before any students are
    matched. Accepting it fixes the project fee and how it is invoiced. A revision replaces the previous one."""

    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        SENT = 'SENT', 'Sent to client'
        ACCEPTED = 'ACCEPTED', 'Accepted'
        CHANGES_REQUESTED = 'CHANGES_REQUESTED', 'Client asked for changes'
        SUPERSEDED = 'SUPERSEDED', 'Replaced by a revision'

    class Terms(models.TextChoices):
        SINGLE = 'SINGLE', 'One payment before work starts'
        MILESTONES = 'MILESTONES', 'Paid milestone by milestone'

    number = models.CharField(max_length=30, blank=True)
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='quotations')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    # [{"description": "...", "details": "one per line", "quantity": "1", "unit_price": "1500.00"}]
    line_items = models.JSONField(default=list)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # What the client pays: the lines less the discount
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment_terms = models.CharField(max_length=12, choices=Terms.choices, default=Terms.SINGLE)
    # With MILESTONES: [{"title": "Design", "percentage": "40"}], the plan the work and invoices follow
    milestones = models.JSONField(default=list, blank=True)
    # What the price covers and what it doesn't, one per line
    included = models.TextField(blank=True)
    excluded = models.TextField(blank=True)
    scope_notes = models.TextField(blank=True)
    client_needs = models.TextField(blank=True)  # what UniPact needs from the client to start, one per line
    delivery = models.TextField(blank=True)
    # Fixed when it is sent: the terms, and UniPact's address and contact details (payments/issuer.py)
    terms = models.TextField(blank=True)
    revisions = models.PositiveSmallIntegerField(null=True, blank=True)  # rounds included, fixed when it is sent
    issuer = models.JSONField(default=dict, blank=True)

    # For admins only: the talent rate for each line, in the same order, and what they are paid in all.
    # Empty on quotations from before talent rates, which leave the project's own fee rule alone
    talent_rates = models.JSONField(default=list, blank=True)
    talent_pay = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    prepared_by = models.CharField(max_length=150, blank=True)
    valid_until = models.DateField()

    created_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, related_name='quotations_created')
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    # The client's answer
    responded_at = models.DateTimeField(null=True, blank=True)
    accepted_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True, related_name='quotations_accepted')
    accepted_name = models.CharField(max_length=150, blank=True)  # the name typed when accepting
    po_number = models.CharField(max_length=60, blank=True)
    po_document = models.FileField(upload_to='client_po/', blank=True, null=True)
    change_request = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            # Drafts have no number yet, and there can be several at once
            models.UniqueConstraint(fields=['number'], condition=~models.Q(number=''), name='unique_quotation_number'),
        ]

    def __str__(self):
        return f"{self.number or 'Draft quotation'} - RM {self.total} - {self.status}"


class DocumentCounter(models.Model):
    """The last number used in each series and year, e.g. UP 2026 -> 101. See payments/numbering.py."""
    series = models.CharField(max_length=20)
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['series', 'year'], name='unique_document_counter')]

    def __str__(self):
        return f"{self.series} {self.year}: {self.last}"


class IssuedDocument(models.Model):
    """A document an admin wrote from one of UniPact's templates (credit note, statement, proposal, NDA...).
    `data` holds everything that was printed, so the same PDF can be produced again."""
    kind = models.CharField(max_length=30)  # a key of payments.documents.KINDS
    number = models.CharField(max_length=40, unique=True)
    company = models.ForeignKey(CompanyProfile, on_delete=models.CASCADE, null=True, blank=True, related_name='documents')
    campaign = models.ForeignKey(Campaign, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    party_name = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    data = models.JSONField(default=dict)
    issuer = models.JSONField(default=dict, blank=True)  # UniPact's details that day (payments/issuer.py)
    issued_on = models.DateField()
    created_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, related_name='documents_created')
    created_at = models.DateTimeField(auto_now_add=True)
    emailed_to = models.EmailField(blank=True)
    emailed_at = models.DateTimeField(null=True, blank=True)
    # Numbers are never reused, so a mistake is cancelled rather than deleted
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.number} - {self.party_name}"
