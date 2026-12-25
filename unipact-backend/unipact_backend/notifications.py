"""
Transactional emails.

Every email uses one branded layout (templates/emails/notification.html + .txt) so the wording lives
here in plain Python. Emails are sent after the database transaction commits, and a failing mail
server never breaks the request that triggered it: the error is logged instead.
"""
import logging
from email.utils import make_msgid, parseaddr

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string

logger = logging.getLogger('unipact.email')


def site_url(path=''):
    return f'{settings.FRONTEND_URL}{path}'


def display_name(user):
    """The friendliest name we have for a user."""
    for attr, field in (('student_profile', 'full_name'), ('company_profile', 'company_name'), ('club_profile', 'club_name')):
        profile = getattr(user, attr, None) if hasattr(user, attr) else None
        if profile and getattr(profile, field, ''):
            return getattr(profile, field)
    return user.get_full_name() or user.email


def sender_domain():
    """The domain of the From address, or None to let Python fall back to the machine's name."""
    return parseaddr(settings.DEFAULT_FROM_EMAIL)[1].rpartition('@')[2] or None


def send_email(to, subject, heading, lines=(), details=(), action_label=None, action_path=None, note=None, preheader=None,
               attachments=(), raise_errors=False):
    """raise_errors=True is for commands run by hand, which must say when the email didn't go."""
    recipients = sorted({email for email in ([to] if isinstance(to, str) else to) if email})
    if not recipients:
        return

    subject = ' '.join(str(subject).split())  # header injection safety: no newlines in the subject
    context = {
        'subject': subject,
        'heading': heading,
        'lines': list(lines),
        'details': [(label, value) for label, value in details if value not in (None, '')],
        'action_label': action_label,
        'action_url': site_url(action_path) if action_path is not None else None,
        'note': note,
        'preheader': preheader or (lines[0] if lines else ''),
        'support_email': settings.SUPPORT_EMAIL,
        'logo_url': site_url('/email-logo.png') if settings.FRONTEND_URL.startswith('https://') else '',
    }
    text_body = render_to_string('emails/notification.txt', context)
    html_body = render_to_string('emails/notification.html', context)

    def deliver():
        try:
            message = EmailMultiAlternatives(
                subject=f'{subject} | UniPact',
                body=text_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                # One email per recipient so addresses are never exposed to each other
                to=recipients[:1],
                bcc=recipients[1:],
                reply_to=[settings.SUPPORT_EMAIL] if settings.SUPPORT_EMAIL else None,
                # Spam filters distrust a Message-ID that names a bare host (e.g. the Render machine)
                headers={'Message-ID': make_msgid(domain=sender_domain())},
            )
            message.attach_alternative(html_body, 'text/html')
            for filename, content, mimetype in attachments:
                message.attach(filename, content, mimetype)
            message.send()
        except Exception:  # noqa: BLE001 - email problems must never break the user's action
            if raise_errors:
                raise
            logger.exception('Failed to send "%s" email to %s', subject, ', '.join(recipients))

    if raise_errors:
        deliver()  # sent now, so the caller learns whether it went
    else:
        transaction.on_commit(deliver)


def _students(campaign):
    return list(campaign.assigned_students.select_related('user'))


# ------------------------------------------------------------------
# Accounts
# ------------------------------------------------------------------

def university_email_verification(profile):
    """Ask a student to confirm the university email they gave us, which shows they are enrolled."""
    from users.utils import university_email_verification_path

    send_email(
        profile.university_email, 'Confirm your university email', 'Confirm your university email',
        [f'Hi {profile.full_name}, please confirm this is your university email. It helps UniPact verify that you are a current student.',
         'If you did not sign up for UniPact, you can ignore this email.'],
        action_label='Confirm university email', action_path=university_email_verification_path(profile),
    )


def welcome(user, verify_path=None):
    role = user.role
    name = display_name(user)
    if role == 'COMPANY':
        intro = f'Thanks for joining UniPact, {name}.'
        about = ('Posting a project is free, and a UniPact admin will propose a team of verified university students '
                 'for you to confirm. Our team is also reviewing your company details.')
        unlocks = 'post your first project'
        action = ('Post a project', '/campaign/new')
    elif role == 'CLUB':
        intro = f'Welcome to UniPact, {name}.'
        about = "We're reviewing your club's details. In the meantime you can browse open quests from companies."
        unlocks = 'finish setting up your account'
        action = ('Browse quests', '/quests')
    else:
        intro = f'Welcome to UniPact, {name}.'
        about = ("A UniPact admin will verify your student status shortly. Once you're verified you become eligible "
                 'to be matched to paid client projects. Keeping your skills and bio up to date helps us match you well.')
        unlocks = 'accept project offers'
        action = ('Complete your profile', '/settings')

    if not verify_path:
        send_email(user.email, 'Welcome to UniPact', 'Your account is ready', [intro, about],
                   action_label=action[0], action_path=action[1])
        return

    # Lead with the confirmation: it is the one thing the person must do, and the subject and inbox
    # preview should say so rather than read like a greeting that can wait.
    days = max(1, settings.EMAIL_VERIFY_TIMEOUT // 86400)
    send_email(
        user.email, 'Confirm your email to get started', 'Confirm your email',
        [f'{intro} Please confirm your email address so you can {unlocks}.',
         about,
         f'The button works once and expires in {days} days.'],
        action_label='Confirm your email', action_path=verify_path,
        note='If you did not create a UniPact account, you can ignore this email.',
    )


def confirm_email(user, verify_path):
    days = max(1, settings.EMAIL_VERIFY_TIMEOUT // 86400)
    send_email(
        user.email, 'Confirm your email address', 'Confirm your email',
        [f'Use the button below to confirm that {user.email} is your address.',
         f'The link works once and expires in {days} days.'],
        action_label='Confirm your email', action_path=verify_path,
        note='If you did not create a UniPact account, you can ignore this email.',
    )


def verification_result(user, approved):
    name = display_name(user)
    if approved:
        send_email(
            user.email, 'Your account is verified', 'You\'re verified',
            [f'Good news, {name}: your UniPact account has been verified.',
             'You now have full access to the marketplace.'],
            action_label='Open your dashboard', action_path='/login',
        )
    else:
        send_email(
            user.email, 'We couldn\'t verify your account', 'Verification unsuccessful',
            [f'Hi {name}, we weren\'t able to verify your account with the details provided.',
             'You can upload a clearer document from your account settings and we\'ll review it again.'],
            action_label='Update your details', action_path='/settings',
        )


def password_reset(user, reset_path):
    minutes = max(1, settings.PASSWORD_RESET_TIMEOUT // 60)
    send_email(
        user.email, 'Reset your password', 'Reset your password',
        [f'We received a request to reset the password for {user.email}.',
         f'Use the button below to choose a new password. The link works once and expires in {minutes} minutes.'],
        action_label='Choose a new password', action_path=reset_path,
        note='If you didn\'t ask for this, you can ignore this email: your password stays the same.',
    )


def account_invitation(user, invite_path, raise_errors=False):
    """An admin created this account: the owner picks their own password from the link."""
    days = max(1, settings.ACCOUNT_INVITE_TIMEOUT // 86400)
    if user.role == 'ADMIN':
        about = ('You have been added to the UniPact team, with access to the admin hub, including the '
                 'Outreach page for WhatsApp messages. Admin passwords need at least 12 characters.')
    elif user.role == 'COMPANY':
        about = ('Post projects for free, and UniPact proposes a team of verified university students for each one. '
                 'Your payment is held in escrow and released only as you approve the work.')
    else:
        about = ('UniPact matches verified university students to paid client projects in their field. You see each '
                 "offer's brief and pay before you accept it.")
    send_email(
        user.email, 'Your UniPact account is ready', 'Set up your UniPact account',
        [f'Hi {display_name(user)}, the UniPact team has created an account for you with this email address '
         f'({user.email}).',
         about,
         f'Choose a password to start using it. The link works once and expires in {days} days.'],
        action_label='Set your password', action_path=invite_path, raise_errors=raise_errors,
        note="If you weren't expecting this, you can ignore this email: the account can't be used until a password "
             'is chosen. If the link has expired, use "Forgot password?" on the sign-in page for a new one.',
    )


def password_changed(user):
    send_email(
        user.email, 'Your password was changed', 'Your password was changed',
        [f'The password for your UniPact account ({user.email}) was just changed.'],
        note='If this wasn\'t you, reset your password straight away using "Forgot password?" on the sign-in page, '
             'and contact us.',
        action_label='Sign in', action_path='/login',
    )


def bank_details_changed(user, student_profile):
    """Alert on any change to payout bank details - real money follows these, so a silent
    change is exactly what an account-takeover attacker would want."""
    masked_account = (
        f'****{student_profile.bank_account_number[-4:]}'
        if student_profile.bank_account_number and len(student_profile.bank_account_number) >= 4
        else 'Not set'
    )
    send_email(
        user.email, 'Your payout bank details were changed', 'Your payout bank details were updated',
        [f'The Malaysian bank details on your UniPact account ({user.email}) were just changed.'],
        details=[
            ('Bank', student_profile.bank_name or 'Not set'),
            ('Account number', masked_account),
            ('Account holder', student_profile.bank_account_holder_name or 'Not set'),
        ],
        note='If this wasn\'t you, change your password immediately using "Forgot password?" on the sign-in page, '
             'restore your correct bank details, and contact us straight away.',
        action_label='Review account settings', action_path='/settings',
    )


def unipact_bank_changed(changed_by, before, after):
    """UniPact's own account, which clients pay into. Every admin hears of it, including the one who did it."""
    from users.models import User

    send_email(
        list(User.objects.filter(role=User.Role.ADMIN, is_active=True).values_list('email', flat=True)) + [settings.SUPPORT_EMAIL],
        'UniPact bank account changed', 'The bank account clients pay into was changed',
        [f'{changed_by.email} changed it in the admin hub. New invoices show the new account.'],
        details=[(f'{label} {name}', details[key]) for label, details in (('New', after), ('Old', before))
                 for name, key in (('bank', 'bank_name'), ('account name', 'bank_account_name'), ('account number', 'bank_account_number'))],
        note='If nobody on your team meant to do this, change it back now and change the password of the account named above.',
        action_label='Check the settings', action_path='/admin/settings',
    )


# ------------------------------------------------------------------
# V3.0 projects
# ------------------------------------------------------------------

def match_offered(campaign, students):
    """Step 1: the admin's pick goes to the students first."""
    send_email(
        [s.user.email for s in students], f'Project offer: "{campaign.title}"', 'You\'ve been offered a client project',
        ['A UniPact admin picked you for a client project. Review the brief and accept or decline it from your dashboard.',
         'The client is only asked to confirm once the team has accepted.'],
        details=[
            ('Project', campaign.title), ('Client', campaign.company.company_name),
            ('Team pay', f'RM {campaign.student_pool()}'),
            ('Deadline', campaign.deadline.strftime('%d %b %Y') if campaign.deadline else 'Flexible'),
            ('Why you were picked', campaign.match_notes),
        ],
        action_label='Review the offer', action_path='/student/dashboard',
    )


def match_ready(campaign):
    """Step 2: every student accepted, so the company can confirm."""
    students = _students(campaign)
    if not students:
        return
    send_email(
        campaign.company.user.email, f'Your team for "{campaign.title}" is ready', 'Your student team is ready',
        ['A UniPact admin picked verified students for your project and they have accepted. '
         'Review their profiles and confirm the match to start the project.'],
        details=[('Project', campaign.title), ('Team', ', '.join(s.full_name for s in students)), ('Note from admin', campaign.match_notes)],
        action_label='Review the match', action_path=f'/manage-campaign/{campaign.id}',
    )


def match_declined(offer):
    """Tell the admins so they can pick someone else."""
    from users.models import User  # local import: notifications is imported by the users app

    campaign = offer.campaign
    remaining = campaign.assigned_students.count()
    send_email(
        list(User.objects.filter(role=User.Role.ADMIN, is_active=True).values_list('email', flat=True)),
        f'{offer.student.full_name} declined "{campaign.title}"', 'A student declined a project offer',
        [f'{offer.student.full_name} declined the offer for "{campaign.title}".',
         'The project is back in the "Needs match" queue.' if remaining == 0
         else f'{remaining} student{"s" if remaining != 1 else ""} remain on the team. Add a replacement or leave the team as it is.'],
        details=[('Project', campaign.title), ('Client', campaign.company.company_name), ('Reason given', offer.decline_reason)],
        action_label='Open projects and matching', action_path='/admin/projects',
    )


def match_withdrawn(campaign, students):
    send_email(
        [s.user.email for s in students], f'Update on "{campaign.title}"', 'A project offer was withdrawn',
        [f'The UniPact team changed the student team for "{campaign.title}", so this offer is no longer open for you.',
         'Nothing is needed from you. We\'ll be in touch when another project fits your skills.'],
        action_label='Open your dashboard', action_path='/student/dashboard',
    )


def match_confirmed(campaign):
    send_email(
        [s.user.email for s in _students(campaign)], f'"{campaign.title}" has started', 'Your project has started',
        [f'{campaign.company.company_name} confirmed the match. You can now see the client\'s files, '
         'invite teammates and submit your work from your workspace.'],
        details=[('Project', campaign.title), ('Deadline', campaign.deadline.strftime('%d %b %Y') if campaign.deadline else 'Flexible')],
        action_label='Open your workspace', action_path='/student/dashboard',
    )


def team_invitation(invitation):
    inviter = invitation.invited_by
    registered = invitation.invitee_student is not None
    send_email(
        invitation.invitee_email, f'{inviter.full_name} invited you to a project team', 'You\'re invited to join a project team',
        [f'{inviter.full_name} invited you to work with them on a UniPact client project.'],
        details=[
            ('Project', invitation.campaign.title),
            ('Client', invitation.campaign.company.company_name),
            ('Your role', invitation.role_in_project),
            ('Payout share', f'{invitation.payout_share_percentage}%'),
            ('Message', invitation.notes),
        ],
        action_label='Review the invitation' if registered else 'Create your student account',
        action_path='/student/dashboard' if registered else '/register/student',
        note=None if registered else f'Sign up with this email address ({invitation.invitee_email}) and the invitation will be waiting on your dashboard.',
    )


def team_invitation_answered(invitation, accepted):
    who = invitation.invitee_student.full_name if invitation.invitee_student else invitation.invitee_email
    send_email(
        invitation.invited_by.user.email,
        f'{who} {"joined" if accepted else "declined"} your team',
        'Your teammate joined the project' if accepted else 'Your invitation was declined',
        [f'{who} {"accepted" if accepted else "declined"} your invitation to "{invitation.campaign.title}".'],
        details=[('Role', invitation.role_in_project)],
        action_label='Open your workspace', action_path='/student/dashboard',
    )


def work_submitted(campaign, submitter_name, title):
    send_email(
        campaign.company.user.email, f'New work submitted for "{campaign.title}"', 'New work is ready for review',
        [f'{submitter_name} submitted work on your project.'],
        details=[('Project', campaign.title), ('Submission', title)],
        action_label='Review the work', action_path=f'/manage-campaign/{campaign.id}',
    )


def project_message(campaign, recipient, sender_name, body, path, attachment_name=''):
    """Someone wrote in a project's conversation while this person wasn't looking at it. Sent at most once
    per PROJECT_MESSAGE_EMAIL_INTERVAL_MINUTES per person per project (campaigns/messaging.py decides)."""
    text = ' '.join(body.split())
    excerpt = text if len(text) <= 300 else f'{text[:297].rstrip()}…'
    attached = f'Attached file: {attachment_name}' if attachment_name else ''
    minutes = settings.PROJECT_MESSAGE_EMAIL_INTERVAL_MINUTES
    at_most = 'one of these emails an hour' if minutes == 60 else f'one of these emails every {minutes} minutes'
    send_email(
        recipient.email, f'New message on "{campaign.title}"', 'You have a new message',
        [line for line in (f'{sender_name} wrote in the conversation for "{campaign.title}":', excerpt and f'“{excerpt}”', attached) if line],
        action_label='Open the conversation', action_path=path,
        note='To reply, open the conversation in UniPact: a reply to this email is not added to it. '
             f'We send at most {at_most} for each project, so there may be more new messages waiting.',
    )


def _local_date(moment):
    from campaigns.workdays import MALAYSIA
    return moment.astimezone(MALAYSIA).strftime('%d %b %Y')


def milestone_approved(campaign, milestone, payouts, auto=False):
    """Tell each student their milestone was accepted and when to expect the payout; if it was accepted
    because the review period ran out, tell the client too."""
    from payments.payouts import due_at

    for payout in payouts:
        student = payout.student
        needs_bank = not student.has_bank_details
        send_email(
            student.user.email, f'Milestone accepted: "{milestone.title}"', 'Your milestone was accepted',
            [f'{campaign.company.company_name} accepted "{milestone.title}".' if not auto
             else f'"{milestone.title}" was accepted automatically because the client\'s review period ended.',
             'Add your bank details in Settings so UniPact can pay you.' if needs_bank
             else f'UniPact will transfer your payout by {_local_date(due_at(payout))}.'],
            details=[('Project', campaign.title), ('Your payout', f'RM {payout.amount}')],
            action_label='Add bank details' if needs_bank else 'Open your workspace',
            action_path='/settings' if needs_bank else '/student/dashboard',
        )
    if auto:
        send_email(
            campaign.company.user.email, f'Milestone accepted automatically: "{milestone.title}"', 'A milestone was accepted automatically',
            [f'"{milestone.title}" was delivered {settings.ACCEPTANCE_WORKING_DAYS} working days ago and was neither approved nor sent back for revision, '
             'so under the Client Service Agreement it is treated as accepted and its payment has been released to the team.',
             'If something is wrong with the work, reply to this email and we will help.'],
            details=[('Project', campaign.title), ('Milestone', milestone.title)],
            action_label='Open project', action_path=f'/manage-campaign/{campaign.id}',
        )


def payouts_due(payouts, due_dates):
    """One reminder to the admins listing student payouts that are close to, or past, their deadline."""
    from users.models import User  # local import: notifications is imported by the users app

    send_email(
        list(User.objects.filter(role=User.Role.ADMIN, is_active=True).values_list('email', flat=True)) + [settings.SUPPORT_EMAIL],
        f'{len(payouts)} student payout{"s" if len(payouts) != 1 else ""} due soon', 'Student payouts are due',
        [f'Talent are paid within {settings.PAYOUT_WORKING_DAYS} working days of the client accepting their work. These payouts are close to that deadline or past it:'],
        details=[
            (f'{p.student.full_name} · {p.campaign.title}',
             f'RM {p.amount}, due {_local_date(due_dates[p.id])}' + ('' if p.student.has_bank_details else ' (waiting for their bank details)'))
            for p in payouts
        ],
        action_label='Open payouts', action_path='/admin/payouts',
    )


def project_completed(campaign, rating=None):
    send_email(
        [s.user.email for s in _students(campaign)], f'"{campaign.title}" is complete', 'Project completed',
        [f'{campaign.company.company_name} approved the work and closed the project. Well done!',
         'The project now appears on your public portfolio. Next, add your part to your Verified Impact Ledger on the project\'s page.'],
        details=[('Project', campaign.title), ('Client rating', f'{rating} out of 5' if rating else None)],
        action_label='Open the project', action_path=f'/student/projects/{campaign.id}',
    )


def impact_statement_signed(campaign):
    send_email(
        [s.user.email for s in _students(campaign)], f'{campaign.company.company_name} confirmed your impact on "{campaign.title}"',
        'Your client signed your impact statement',
        [f'{campaign.company.company_name} signed off the results of "{campaign.title}".',
         'Add what you built and your before/after screenshots, and UniPact will publish your Verified Impact Ledger - '
         'a shareable proof of work for your CV and LinkedIn.'],
        action_label='Build your ledger', action_path=f'/student/projects/{campaign.id}',
    )


def impact_ledger_published(ledger):
    send_email(
        ledger.student.user.email, 'Your Verified Impact Ledger is live', 'Your Verified Impact Ledger is published',
        [f'Your proof of work for "{ledger.campaign.title}" with {ledger.campaign.company.company_name} is now public.',
         'Share the link on your CV, LinkedIn or job applications - anyone who opens it sees it was confirmed by the client and verified by UniPact.'],
        details=[('Ledger ID', ledger.slug)],
        action_label='View your ledger', action_path=f'/ledger/{ledger.slug}',
    )


# ------------------------------------------------------------------
# V2.2.1 club track
# ------------------------------------------------------------------

def club_member_invitation(shadow):
    club = shadow.invited_by
    send_email(
        shadow.email, f'{club.club_name} invited you to their committee', 'You\'re invited to join your club on UniPact',
        [f'{club.club_name} added you to their committee on UniPact.',
         'Accept the invitation to set up your account and appear on the club\'s roster.'],
        details=[('Club', club.club_name), ('University', club.university), ('Your role', shadow.role)],
        action_label='Accept invitation', action_path=f'/join-club?token={shadow.token}',
        note=f'The link expires in {settings.CLUB_INVITE_TTL_DAYS} days. If you weren\'t expecting this, you can ignore this email.',
    )


def club_member_joined(shadow):
    club = shadow.invited_by
    name = shadow.user.get_full_name() if shadow.user else shadow.email
    send_email(
        club.user.email, f'{name} joined {club.club_name}', 'A committee member joined',
        [f'{name} accepted your invitation and is now on your club\'s roster.'],
        details=[('Member', name), ('Email', shadow.email), ('Role', shadow.role)],
        action_label='View your committee', action_path='/student/dashboard',
    )


def club_application_received(application):
    campaign = application.campaign
    send_email(
        campaign.company.user.email, f'New proposal for "{campaign.title}"', 'A club sent a proposal',
        [f'{application.club.club_name} applied to your quest.'],
        details=[('Quest', campaign.title), ('Club', application.club.club_name), ('University', application.club.university)],
        action_label='Review proposals', action_path=f'/manage-campaign/{campaign.id}',
    )


def club_contract_awarded(application):
    send_email(
        application.club.user.email, f'You won "{application.campaign.title}"', 'Your club won the contract',
        [f'{application.campaign.company.company_name} awarded your club the contract. '
         'Upload your deliverable from your dashboard when the work is ready.'],
        details=[('Quest', application.campaign.title), ('Budget', f'RM {application.campaign.budget}')],
        action_label='Open your dashboard', action_path='/student/dashboard',
    )


# ------------------------------------------------------------------
# Payments
# ------------------------------------------------------------------

def project_fee_due(campaign, outstanding):
    """No online checkout yet: ask the admins to invoice the client for a bank transfer."""
    from users.models import User  # local import: notifications is imported by the users app

    send_email(
        list(User.objects.filter(role=User.Role.ADMIN, is_active=True).values_list('email', flat=True)) + [settings.SUPPORT_EMAIL],
        f'Invoice needed: "{campaign.title}"', 'A client is ready to pay a project fee',
        [f'{campaign.company.company_name} tried to confirm their student team. Send them an invoice with the UniPact bank details, '
         'then record the transfer under Billing & escrow once it arrives. The client can confirm the match after that.'],
        details=[('Project', campaign.title), ('Client', campaign.company.company_name),
                 ('Client email', campaign.company.user.email), ('Amount due', f'RM {outstanding}')],
        action_label='Open projects and matching', action_path='/admin/projects',
    )


def quotation_sent(quotation, pdf):
    """The client's quotation, with the PDF attached and a link to accept it."""
    campaign = quotation.campaign
    send_email(
        campaign.company.user.email, f'Quotation {quotation.number} for "{campaign.title}"', 'Your quotation from UniPact',
        [f'Thanks for meeting us about "{campaign.title}". Here is our quotation.',
         'Accept it on your project page; you can add your purchase order (PO) number there. Once it is accepted, '
         'we pick your student team.'],
        details=[('Quotation', quotation.number), ('Total', f'RM {quotation.total}'),
                 ('Payment', quotation.get_payment_terms_display()), ('Valid until', quotation.valid_until.strftime('%d %b %Y'))],
        action_label='Review the quotation', action_path=f'/manage-campaign/{campaign.id}',
        attachments=[(f'{quotation.number}.pdf', pdf, 'application/pdf')],
    )


def quotation_answered(quotation):
    """Tell the admins the client accepted the quotation (so the team can be picked) or wants changes."""
    from users.models import User  # local import: notifications is imported by the users app

    campaign = quotation.campaign
    accepted = quotation.status == 'ACCEPTED'
    send_email(
        list(User.objects.filter(role=User.Role.ADMIN, is_active=True).values_list('email', flat=True)) + [settings.SUPPORT_EMAIL],
        f'Quotation {quotation.number} {"accepted" if accepted else "needs changes"}: "{campaign.title}"',
        'A client accepted a quotation' if accepted else 'A client asked for changes to a quotation',
        [f'{campaign.company.company_name} accepted the quotation. You can now match students to the project.' if accepted
         else f'{campaign.company.company_name} asked for changes: "{quotation.change_request}". Send them a revised quotation.'],
        details=[('Project', campaign.title), ('Quotation', quotation.number), ('Total', f'RM {quotation.total}'),
                 ('Accepted by', quotation.accepted_name or None), ('PO number', quotation.po_number or None)],
        action_label='Open projects and matching', action_path='/admin/projects',
    )


def project_invoice(invoice, pdf):
    """The client chose bank transfer: their invoice, with UniPact's bank details and the PDF attached."""
    send_email(
        invoice.bill_to_email, f'Invoice {invoice.number} for "{invoice.project_title}"', 'Your invoice',
        [f'Thanks for confirming your student team for "{invoice.project_title}". Here is the invoice for the '
         'project fee; the PDF is attached for your records.',
         'Pay by bank transfer to the account below and quote the invoice number as your reference. '
         "Your project starts as soon as we record the payment, and we'll email you a receipt."],
        details=[
            ('Invoice', invoice.number),
            ('Amount due', f'RM {invoice.amount}'),
            ('Pay by', invoice.due_date.strftime('%d %b %Y')),
            ('Bank', invoice.bank_name),
            ('Account name', invoice.bank_account_name),
            ('Account number', invoice.bank_account_number),
            ('Payment reference', invoice.number),
        ],
        action_label='View your project', action_path=f'/manage-campaign/{invoice.campaign_id}',
        attachments=[(f'{invoice.number}.pdf', pdf, 'application/pdf')],
    )


def project_invoice_sent(invoice):
    """Tell the admins which transfer to watch for, now that nobody has to write the invoice by hand."""
    from users.models import User  # local import: notifications is imported by the users app

    send_email(
        list(User.objects.filter(role=User.Role.ADMIN, is_active=True).values_list('email', flat=True)) + [settings.SUPPORT_EMAIL],
        f'Invoice {invoice.number} sent: "{invoice.project_title}"', 'A client is paying by bank transfer',
        [f'{invoice.bill_to_name} chose to pay by bank transfer, so they were emailed invoice {invoice.number}. '
         'When the transfer arrives, record it under Billing & escrow. The project starts automatically once '
         'it is paid in full.'],
        details=[('Project', invoice.project_title), ('Client', invoice.bill_to_name),
                 ('Client email', invoice.bill_to_email), ('Amount due', f'RM {invoice.amount}'),
                 ('Their reference', invoice.number), ('Due', invoice.due_date.strftime('%d %b %Y'))],
        action_label='Open projects and matching', action_path='/admin/projects',
    )


def payment_needs_attention(problem, transaction_obj):
    """An online payment that a human must sort out, e.g. a wrong amount or a client who paid twice."""
    from users.models import User  # local import: notifications is imported by the users app

    campaign = transaction_obj.related_campaign
    send_email(
        list(User.objects.filter(role=User.Role.ADMIN, is_active=True).values_list('email', flat=True)) + [settings.SUPPORT_EMAIL],
        'Payment needs attention', 'An online payment needs attention',
        [problem],
        details=[('Client', transaction_obj.company.company_name), ('Project', campaign.title if campaign else None),
                 ('Transaction', f'TX-{transaction_obj.id}'), ('ToyyibPay bill', transaction_obj.provider_bill_code or None)],
        action_label='Open admin dashboard', action_path='/admin',
    )


def payment_receipt(transaction_obj, outstanding=None):
    from payments import receipts  # local import: notifications is imported by the payments app

    company = transaction_obj.company
    campaign = transaction_obj.related_campaign
    if transaction_obj.transaction_type == 'SUBSCRIPTION':
        kind = 'Pro plan subscription' if transaction_obj.amount >= 499 else 'Card verification'
    elif transaction_obj.transaction_type == 'PROJECT_FEE':
        kind = 'Project fee (held in escrow)'
    else:
        kind = "Finder's fee"
    lines = [f'Thanks, {company.company_name}. We received your payment.']
    if transaction_obj.is_test:
        lines = ['This was a TEST payment through the ToyyibPay sandbox. No real money was received.']
    if outstanding is not None and outstanding > 0:
        lines.append(f'RM {outstanding} of the project fee is still outstanding.')
    elif campaign and campaign.status == 'MATCHED' and not campaign.is_match_finalized:
        lines.append('Your project fee is paid in full. Confirm the match to start the project.')
    elif campaign and campaign.status == 'IN_PROGRESS' and outstanding is not None and outstanding <= 0:
        lines.append('Your project fee is paid in full, and your student team can start work.')
    attachments = []
    if receipts.has_receipt(transaction_obj):
        # The client already paid: a problem drawing the PDF must not stop them being told it arrived
        try:
            attachments = [(f'{receipts.ensure_number(transaction_obj)}.pdf', receipts.render_receipt_pdf(transaction_obj), 'application/pdf')]
            lines.append('Your official receipt is attached.')
        except Exception:
            logger.exception('Could not draw the official receipt for TX-%s', transaction_obj.id)
    send_email(
        company.user.email, 'Payment receipt', 'Payment received',
        lines,
        details=[
            ('Description', kind),
            ('Project', campaign.title if campaign else None),
            ('Amount', f'RM {transaction_obj.amount}'),
            ('Receipt', transaction_obj.receipt_number or None),
            ('Reference', f'TX-{transaction_obj.id}'),
            ('Bank reference', transaction_obj.reference or None),
            ('Date', transaction_obj.created_at.strftime('%d %b %Y')),
        ],
        action_label='Open project' if campaign else 'View billing',
        action_path=f'/manage-campaign/{campaign.id}' if campaign else '/company/treasury',
        attachments=attachments,
    )


def document_issued(document, pdf, filename, message=''):
    """A document from UniPact's templates, sent to the person it is for."""
    from payments.documents import KINDS

    title = KINDS[document.kind]['title']
    send_email(
        document.emailed_to, f'{title} {document.number} from UniPact', title,
        [line for line in str(message or '').splitlines() if line.strip()] or [
            f'Hello {document.party_name}. Please find the attached {title.lower()} from UniPact. Reply to this email if you have any questions.'],
        details=[('Reference', document.number), ('Date', document.issued_on.strftime('%d %b %Y'))],
        attachments=[(filename, pdf, 'application/pdf')],
    )


def payout_released(payout):
    student = payout.student
    masked_account = f"****{payout.bank_account_number[-4:]}" if len(payout.bank_account_number) >= 4 else payout.bank_account_number
    send_email(
        student.user.email,
        f'Payout disbursed: RM {payout.amount}',
        'Project payout disbursed',
        [
            f'Hi {student.full_name}, your project payout of RM {payout.amount} has been disbursed via Malaysian bank transfer.'
        ],
        details=[
            ('Project', payout.campaign.title),
            ('Amount', f'RM {payout.amount}'),
            ('Bank', payout.bank_name or 'Bank Transfer'),
            ('Account Number', masked_account or 'On File'),
            ('Transfer Reference', payout.transfer_reference or 'Disbursed'),
            ('Disbursed Date', payout.paid_at.strftime('%d %b %Y') if payout.paid_at else 'Today'),
        ],
        action_label='View earnings & payouts', action_path='/student/dashboard',
        note='Depending on your bank, funds typically reflect in your account within a few minutes to 1 business day.'
    )

