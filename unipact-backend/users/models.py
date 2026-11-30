from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _

class User(AbstractUser):
    class Role(models.TextChoices):
        COMPANY = 'COMPANY', _('Company')
        CLUB = 'CLUB', _('Club')
        ADMIN = 'ADMIN', _('Admin')
        STUDENT = 'STUDENT', _('Student')
        # University staff on UniPact Campus: lecturers (club advisors), SDCL officers, deans. Invited by an admin.
        STAFF = 'STAFF', _('University staff')

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    email = models.EmailField(_('email address'), unique=True)
    is_verified = models.BooleanField(default=False)  # Identity verified by an admin from uploaded documents
    email_verified = models.BooleanField(default=False)  # Owner of the address clicked the link we emailed them
    # When the user agreed to the Terms of Service and Privacy Policy at sign-up (PDPA consent record)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'role']

    def __str__(self):
        return self.email

class CompanyProfile(models.Model):
    class Tier(models.TextChoices):
        FREE = 'FREE', _('Free Tier')
        PRO = 'PRO', _('Pro Tier')

    class VerificationStatus(models.TextChoices):
        PENDING_REVIEW = 'PENDING_REVIEW', _('Pending Review (Silent)')
        HIGH_RISK = 'HIGH_RISK', _('High Risk (Public Domain)')
        VERIFIED = 'VERIFIED', _('Verified')
        REJECTED = 'REJECTED', _('Rejected')

    class OrgType(models.TextChoices):
        COMPANY = 'COMPANY', _('Company (SSM)')
        NGO = 'NGO', _('NGO (ROS / KDN)')
        # A university student club or society hiring UniPact students (not the CLUB role, which is the
        # postponed SRS v2.2.1 club sponsorship side). Clubs have no SSM or ROS number.
        CLUB = 'CLUB', _('Student club / society')

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='company_profile')
    company_name = models.CharField(max_length=255)
    org_type = models.CharField(max_length=10, choices=OrgType.choices, default=OrgType.COMPANY)
    # SSM's 12-digit number for a company (e.g. 202603205508), or the ROS number for an NGO (e.g. PPM-011-10-25022025)
    registration_number = models.CharField(max_length=30, blank=True)
    # A student club's university; its proof is a project proposal signed by its advisor and deputy dean,
    # uploaded as ssm_document
    university = models.CharField(max_length=255, blank=True)
    company_details = models.TextField(blank=True)
    tier = models.CharField(max_length=10, choices=Tier.choices, default=Tier.FREE)
    verification_status = models.CharField(
        max_length=20, 
        choices=VerificationStatus.choices, 
        default=VerificationStatus.PENDING_REVIEW
    )
    ssm_document = models.FileField(upload_to='company_docs/', blank=True, null=True)
    logo = models.ImageField(upload_to='profile_photos/companies/', blank=True, null=True)
    
    # Payment Method Details (Mock Storage)
    card_last_4 = models.CharField(max_length=4, blank=True, null=True)
    card_brand = models.CharField(max_length=20, blank=True, null=True)

    def __str__(self):
        return self.company_name

class ClubProfile(models.Model):
    class VerificationStatus(models.TextChoices):
        PENDING_VERIFICATION = 'PENDING_VERIFICATION', _('Pending Verification')
        VERIFIED = 'VERIFIED', _('Verified')
        REJECTED = 'REJECTED', _('Rejected')

    class Rank(models.TextChoices):
        S = 'S', _('S-Class')
        A = 'A', _('A-Class')
        B = 'B', _('B-Class')
        C = 'C', _('C-Class')

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='club_profile')
    club_name = models.CharField(max_length=255)
    university = models.CharField(max_length=255)
    verification_status = models.CharField(
        max_length=25, 
        choices=VerificationStatus.choices, 
        default=VerificationStatus.PENDING_VERIFICATION
    )
    rank = models.CharField(
        max_length=2,
        choices=Rank.choices,
        default=Rank.C
    )
    verification_document = models.FileField(upload_to='club_docs/', blank=True, null=True)
    logo = models.ImageField(upload_to='profile_photos/clubs/', blank=True, null=True)

    # Rank Calculation
    def calculate_rank(self):
        # Avoid circular import
        from reviews.models import Review
        from django.db.models import Avg
        from django.utils import timezone
        from datetime import timedelta

        # Rolling Window: Last 365 Days
        one_year_ago = timezone.now() - timedelta(days=365)
        
        recent_reviews = Review.objects.filter(reviewee=self, created_at__gte=one_year_ago)
        avg_rating = recent_reviews.aggregate(Avg('rating'))['rating__avg']
        
        if avg_rating is None:
            self.rank = 'C' # Default start or Reset if inactive
        elif avg_rating >= 4.5:
            self.rank = 'S'
        elif avg_rating >= 4.0:
            self.rank = 'A'
        elif avg_rating >= 3.0:
            self.rank = 'B'
        else:
            self.rank = 'C'
        
        self.save()

    def __str__(self):
        return self.club_name

class StudentProfile(models.Model):
    class VerificationStatus(models.TextChoices):
        PENDING_VERIFICATION = 'PENDING_VERIFICATION', _('Pending Verification')
        VERIFIED = 'VERIFIED', _('Verified')
        REJECTED = 'REJECTED', _('Rejected')

    class DomainFocus(models.TextChoices):
        SOFTWARE_DEV = 'SOFTWARE_DEV', _('Software Development')
        MARKETING = 'MARKETING', _('Digital Marketing')
        BOTH = 'BOTH', _('Both Domains')

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_profile')
    full_name = models.CharField(max_length=255)
    university = models.CharField(max_length=255)
    major = models.CharField(max_length=255, blank=True)
    domain_focus = models.CharField(
        max_length=20, 
        choices=DomainFocus.choices, 
        default=DomainFocus.SOFTWARE_DEV
    )
    verification_status = models.CharField(
        max_length=25,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING_VERIFICATION
    )
    verification_document = models.FileField(upload_to='student_docs/', blank=True, null=True)
    profile_photo = models.ImageField(upload_to='profile_photos/students/', blank=True, null=True)
    secondary_email = models.EmailField(blank=True, null=True)
    
    # Lightweight Club Affiliation per REQ-3.6.2 (Forward-compatible with postponed v2.2.1)
    club_affiliation_name = models.CharField(max_length=255, blank=True, null=True)
    club_affiliation_role = models.CharField(max_length=255, blank=True, null=True)
    
    skills = models.JSONField(default=list, blank=True)
    bio = models.TextField(blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=5.0)

    # Malaysian Bank Account Details for Project Payouts
    # Contact and availability, collected at sign-up so admins can match and reach students quickly
    whatsapp_number = models.CharField(max_length=20, blank=True)  # stored as +60XXXXXXXXX
    university_email = models.EmailField(blank=True)
    university_email_verified_at = models.DateTimeField(null=True, blank=True)
    year_of_study = models.PositiveSmallIntegerField(null=True, blank=True)  # 1-5
    current_semester = models.PositiveSmallIntegerField(null=True, blank=True)  # 1, 2, or 3 for a short semester
    linkedin_url = models.URLField(blank=True)
    portfolio_url = models.URLField(blank=True)  # GitHub, Canva, Behance, Google Drive... any link that shows their work

    class WeeklyAvailability(models.TextChoices):
        UP_TO_5 = '1-5', _('1-5 hours a week')
        UP_TO_10 = '6-10', _('6-10 hours a week')
        UP_TO_15 = '11-15', _('11-15 hours a week')
        OVER_15 = '16+', _('16+ hours a week')

    weekly_availability = models.CharField(max_length=10, choices=WeeklyAvailability.choices, blank=True)

    bank_name = models.CharField(max_length=100, blank=True, null=True)
    bank_account_number = models.CharField(max_length=50, blank=True, null=True)
    bank_account_holder_name = models.CharField(max_length=255, blank=True, null=True)
    duitnow_id = models.CharField(max_length=50, blank=True, null=True)

    def __str__(self):
        return f"{self.full_name} ({self.university})"

    @property
    def has_bank_details(self):
        """Enough on file for UniPact to make a bank transfer."""
        return bool(self.bank_name and self.bank_account_number)

    def public_rating(self):
        """The average client rating, or None until a client has rated one of their completed projects.
        The stored default of 5.0 would otherwise make brand-new students look proven."""
        from campaigns.models import Campaign, ProjectImpactReport  # campaigns imports users

        rated = ProjectImpactReport.objects.filter(
            campaign__assigned_students=self,
            campaign__status=Campaign.Status.COMPLETED,
            client_rating__isnull=False,
        ).exists()
        return str(self.rating) if rated else None


class ShadowUser(models.Model):
    """
    Represents an invited user who hasn't registered yet.
    """
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=50) # e.g. "Committee Member"
    invited_by = models.ForeignKey(ClubProfile, on_delete=models.CASCADE, related_name='invited_shadows')
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='shadow_membership')
    token = models.CharField(max_length=64, unique=True)
    is_claimed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_expired(self):
        from datetime import timedelta
        from django.conf import settings
        from django.utils import timezone
        return timezone.now() > self.created_at + timedelta(days=settings.CLUB_INVITE_TTL_DAYS)

    def __str__(self):
        return f"Shadow: {self.email}"

class SystemLog(models.Model):
    class Category(models.TextChoices):
        FINANCIAL = 'FINANCIAL', _('Financial')
        SECURITY = 'SECURITY', _('Security')
        MARKETPLACE = 'MARKETPLACE', _('Marketplace')
        GROWTH = 'GROWTH', _('Growth')
    
    class Level(models.TextChoices):
        INFO = 'INFO', _('Info')
        SUCCESS = 'SUCCESS', _('Success')
        WARNING = 'WARNING', _('Warning')
        CRITICAL = 'CRITICAL', _('Critical')

    created_at = models.DateTimeField(auto_now_add=True)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.GROWTH)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.INFO)
    message = models.TextField()

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.category}] {self.message}"


class AgreementAcceptance(models.Model):
    """A user's in-app acceptance of one version of the Talent or Client Service Agreement."""
    class Agreement(models.TextChoices):
        TALENT = 'TALENT', 'Talent Agreement'
        CLIENT = 'CLIENT', 'Client Service Agreement'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='agreement_acceptances')
    agreement = models.CharField(max_length=20, choices=Agreement.choices)
    version = models.CharField(max_length=40)
    accepted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'agreement', 'version'], name='unique_agreement_acceptance'),
        ]
        ordering = ['-accepted_at']

    def __str__(self):
        return f"{self.user.email} accepted {self.agreement} {self.version}"


class DeviceToken(models.Model):
    """A phone with the UniPact app that may receive push notifications (Firebase Cloud Messaging token)."""
    class Platform(models.TextChoices):
        ANDROID = 'android', 'Android'
        IOS = 'ios', 'iOS'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='device_tokens')
    token = models.CharField(max_length=4096)
    token_hash = models.CharField(max_length=64, unique=True)  # sha256 of the token, so it can be unique and indexed
    platform = models.CharField(max_length=10, choices=Platform.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.email} ({self.platform})'
