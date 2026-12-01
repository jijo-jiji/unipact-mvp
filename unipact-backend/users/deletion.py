"""Deleting an account from inside the app (required by the App Store, and good practice everywhere).

The account is anonymised rather than removed: invoices, payouts, approval trails and GHOCS records point at it and
must stay correct (and some must be kept by law), so those rows remain, but everything that identifies the person
(name, email, phone, bank details, documents, photos) is wiped and the account can never sign in again.

Some accounts can't be deleted yet, e.g. while a project is in progress or money is still owed to or by them:
`blockers()` lists why, so the person can finish up first or contact support.
"""
from django.db import transaction
from django.utils import timezone

from .models import User

DELETED_DOMAIN = 'deleted.unipact.invalid'


def blockers(user):
    """Reasons this account can't be deleted right now (an empty list means it can)."""
    from campaigns.models import Campaign
    from payments.models import Invoice, Payout

    reasons = []
    if user.is_superuser or user.role == User.Role.ADMIN:
        reasons.append('Admin accounts are removed by another admin, not from the app.')
    active = (Campaign.Status.MATCHED, Campaign.Status.IN_PROGRESS)
    company = getattr(user, 'company_profile', None) if hasattr(user, 'company_profile') else None
    if company:
        if company.campaigns.filter(status__in=active).exists():
            reasons.append('You have a project in progress. Finish or cancel it first.')
        if Invoice.objects.filter(company=company, status=Invoice.Status.ISSUED).exists():
            reasons.append('You have an unpaid invoice.')
    student = getattr(user, 'student_profile', None) if hasattr(user, 'student_profile') else None
    if student:
        if student.assigned_jobs.filter(status__in=active).exists():
            reasons.append('You are working on a project. Finish it first.')
        if Payout.objects.filter(student=student, status__in=(Payout.Status.PENDING, Payout.Status.PROCESSING)).exists():
            reasons.append('UniPact still owes you a payout. We pay it before closing your account.')
    return reasons


def _wipe_files(profile, *fields):
    for field in fields:
        file = getattr(profile, field, None)
        if file:
            file.delete(save=False)
        setattr(profile, field, None)


@transaction.atomic
def delete_account(user):
    """Anonymise the account and end its campus roles. Call only when blockers(user) is empty."""
    from campus.models import PilotAccess, RoleAssignment

    old_email = user.email
    today = timezone.localdate()

    student = getattr(user, 'student_profile', None) if hasattr(user, 'student_profile') else None
    if student:
        _wipe_files(student, 'verification_document', 'profile_photo')
        student.full_name = 'Deleted user'
        for field in ('major', 'bio', 'whatsapp_number', 'university_email', 'linkedin_url', 'portfolio_url'):
            setattr(student, field, '')
        for field in ('secondary_email', 'club_affiliation_name', 'club_affiliation_role', 'bank_name',
                      'bank_account_number', 'bank_account_holder_name', 'duitnow_id'):
            setattr(student, field, None)
        student.skills = []
        student.save()
    company = getattr(user, 'company_profile', None) if hasattr(user, 'company_profile') else None
    if company:
        _wipe_files(company, 'ssm_document', 'logo')
        company.company_name = 'Deleted account'
        company.company_details = ''
        company.registration_number = ''
        company.card_last_4 = company.card_brand = None
        company.save()
    club = getattr(user, 'club_profile', None) if hasattr(user, 'club_profile') else None
    if club:
        _wipe_files(club, 'verification_document', 'logo')
        club.club_name = 'Deleted account'
        club.save()
    staff = getattr(user, 'staff_profile', None) if hasattr(user, 'staff_profile') else None
    if staff:
        staff.full_name = 'Deleted user'
        staff.staff_id = staff.phone = staff.title = ''
        staff.save()

    # Campus: their roles end today (signature steps fall to whoever else holds the role); off the pilot list
    for assignment in RoleAssignment.objects.current().filter(user=user):
        assignment.ends_on = max(today, assignment.starts_on)
        assignment.ended_at = timezone.now()
        assignment.save(update_fields=['ends_on', 'ended_at'])
    PilotAccess.objects.filter(email__iexact=old_email).delete()
    if hasattr(user, 'device_tokens'):
        user.device_tokens.all().delete()

    user.email = user.username = f'deleted-{user.pk}@{DELETED_DOMAIN}'
    user.first_name = user.last_name = ''
    user.set_unusable_password()
    user.is_active = False
    user.email_verified = False
    user.save()
    return old_email
