import getpass
import os

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.utils import timezone

from users.models import User
from unipact_backend.demo_data import demo_accounts_queryset


class Command(BaseCommand):
    help = (
        'Create a UniPact admin account (role ADMIN, staff and superuser). '
        'The password is asked for interactively, or read from the ADMIN_PASSWORD environment variable '
        'for non-interactive hosts. It must pass the same strength rules as user sign-ups. '
        'With --invite nobody types a password: the new admin is emailed a link to choose their own.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--email', required=True, help='Admin email address, used to sign in')
        parser.add_argument('--name', default='', help='Admin full name (optional)')
        parser.add_argument('--reset-password', action='store_true', help='Set a new password if this admin already exists')
        parser.add_argument('--invite', action='store_true',
                            help='Email the admin a "set your password" link instead of asking for a password '
                                 '(run it again to resend while they have not used it)')

    def handle(self, *args, **options):
        email = options['email'].strip().lower()
        try:
            validate_email(email)
        except ValidationError:
            raise CommandError(f'"{email}" is not a valid email address.')

        existing = User.objects.filter(email__iexact=email).first()
        if existing and existing.role != User.Role.ADMIN:
            raise CommandError(f'{email} already belongs to a {existing.role.lower()} account. Use a different email for the admin.')
        if options['invite']:
            return self._invite(email, existing, options['name'])
        if existing and not options['reset_password']:
            raise CommandError(f'Admin {email} already exists. Add --reset-password to set a new password.')

        probe = existing or User(email=email, username=email, first_name=options['name'])
        password = self._get_password(probe)

        if existing:
            existing.set_password(password)
            existing.is_active = True
            existing.save(update_fields=['password', 'is_active'])
            self.stdout.write(self.style.SUCCESS(f'Password updated for admin {email}.'))
        else:
            first, _, last = options['name'].partition(' ')
            User.objects.create_superuser(
                username=email, email=email, password=password, role=User.Role.ADMIN,
                first_name=first, last_name=last, is_verified=True, terms_accepted_at=timezone.now(),
            )
            self.stdout.write(self.style.SUCCESS(f'Admin account created: {email}'))

        demo = demo_accounts_queryset()
        if demo.exists():
            self.stdout.write(self.style.WARNING(
                f'\nWarning: {demo.count()} demo account(s) with publicly known passwords exist in this database. '
                'Remove them with: python manage.py remove_demo_accounts --yes'
            ))

    def _invite(self, email, existing, name):
        from unipact_backend import notifications
        from users.utils import invitation_path, log_event
        from users.models import SystemLog

        if existing and existing.has_usable_password():
            raise CommandError(f'Admin {email} has already set a password. They can use "Forgot password?" on the sign-in page.')
        if existing:
            user = existing
            if not user.is_active:
                user.is_active = True
                user.save(update_fields=['is_active'])
            action = 'Invitation sent again'
        else:
            first, _, last = name.partition(' ')
            # No password yet: the account can't be signed in to until the link is used
            user = User.objects.create_superuser(
                username=email, email=email, password=None, role=User.Role.ADMIN,
                first_name=first, last_name=last, is_verified=True,
            )
            action = 'Admin account created and invitation sent'
        days = max(1, settings.ACCOUNT_INVITE_TIMEOUT // 86400)
        path = invitation_path(user)
        try:
            notifications.account_invitation(user, path, raise_errors=True)
        except Exception as exc:  # noqa: BLE001 - report it plainly instead of a traceback
            log_event(SystemLog.Category.SECURITY, SystemLog.Level.WARNING, f'Admin invitation email to {email} failed: {exc!r}')
            self.stdout.write(self.style.ERROR(
                f'The account {email} is ready, but the email could NOT be sent ({type(exc).__name__}: {exc}).\n'
                'Check the EMAIL_* settings (try: python manage.py sendtestemail you@example.com), '
                'then run this command again to resend.\n'
                f'Or pass this one-time link to them privately (it works once, for {days} days):\n'
                f'{notifications.site_url(path)}'
            ))
            return
        log_event(SystemLog.Category.SECURITY, SystemLog.Level.INFO, f'Admin invitation emailed to {email}')
        self.stdout.write(self.style.SUCCESS(f'{action} to {email}. The link works once and expires in {days} days.'))

    def _get_password(self, probe):
        password = os.environ.get('ADMIN_PASSWORD')
        if password is None:
            if not self.stdin_is_interactive():
                raise CommandError('Set the ADMIN_PASSWORD environment variable or run this command in an interactive terminal.')
            password = getpass.getpass('Admin password: ')
            if password != getpass.getpass('Confirm password: '):
                raise CommandError('The passwords did not match.')
        try:
            validate_password(password, user=probe)
        except ValidationError as exc:
            raise CommandError('Password rejected: ' + ' '.join(exc.messages))
        if len(password) < 12:
            raise CommandError('Password rejected: admin passwords must be at least 12 characters.')
        return password

    @staticmethod
    def stdin_is_interactive():
        import sys
        return sys.stdin.isatty()
