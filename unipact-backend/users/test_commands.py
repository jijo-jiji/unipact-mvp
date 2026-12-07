import csv
import json
import os
import tempfile
from io import StringIO
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from users.models import User
from unipact_backend.demo_data import refuse_in_production



class CreateAdminCommandTests(TestCase):
    def run_command(self, password, *args):
        out = StringIO()
        with mock.patch.dict('os.environ', {'ADMIN_PASSWORD': password}):
            call_command('create_admin', *args, stdout=out)
        return out.getvalue()

    def test_creates_admin_with_strong_password(self):
        output = self.run_command('Correct-Horse-Battery-42', '--email', 'Ops@UniPact.my', '--name', 'Nur Aisyah')
        admin = User.objects.get(email='ops@unipact.my')
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertTrue(admin.is_superuser and admin.is_staff and admin.is_verified)
        self.assertTrue(admin.check_password('Correct-Horse-Battery-42'))
        self.assertIn('Admin account created', output)

    def test_rejects_weak_or_short_passwords(self):
        for weak in ('password123', 'Short-Pass1'):
            with self.assertRaises(CommandError):
                self.run_command(weak, '--email', 'ops@unipact.my')
        self.assertFalse(User.objects.filter(email='ops@unipact.my').exists())

    def test_existing_admin_needs_reset_flag(self):
        self.run_command('Correct-Horse-Battery-42', '--email', 'ops@unipact.my')
        with self.assertRaises(CommandError):
            self.run_command('Another-Strong-Pass-77', '--email', 'ops@unipact.my')
        self.run_command('Another-Strong-Pass-77', '--email', 'ops@unipact.my', '--reset-password')
        self.assertTrue(User.objects.get(email='ops@unipact.my').check_password('Another-Strong-Pass-77'))

    def test_warns_when_demo_accounts_exist(self):
        User.objects.create_user(username='company@unipact.com', email='company@unipact.com', password='x', role=User.Role.COMPANY)
        output = self.run_command('Correct-Horse-Battery-42', '--email', 'ops@unipact.my')
        self.assertIn('demo account', output)


class CreateAdminInviteTests(TestCase):
    """--invite: no password typed anywhere; the new admin chooses one from an emailed link."""

    def invite(self, email='ops@example.test', name='Nur Aisyah'):
        from django.core import mail
        out = StringIO()
        with self.captureOnCommitCallbacks(execute=True):
            call_command('create_admin', '--email', email, '--name', name, '--invite', stdout=out)
        return out.getvalue(), mail.outbox[-1]

    def link_token(self, message):
        import re
        from urllib.parse import unquote
        return unquote(re.search(r'/welcome\?token=([^\s"&<]+)', message.body).group(1))

    def test_creates_admin_without_password_and_emails_a_link(self):
        output, message = self.invite()
        admin = User.objects.get(email='ops@example.test')
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertTrue(admin.is_superuser and admin.is_staff)
        self.assertFalse(admin.has_usable_password())  # can't sign in until the link is used
        self.assertIn('invitation sent', output)
        self.assertEqual(message.to, ['ops@example.test'])
        self.assertIn('Nur Aisyah', message.body)

        token = self.link_token(message)
        short = self.client.post('/api/users/invitation/accept/', {'token': token, 'password': 'Short-Pass1', 'accept_terms': True},
                                 content_type='application/json')
        self.assertEqual(short.status_code, 400)  # admins need 12+ characters
        ok = self.client.post('/api/users/invitation/accept/', {'token': token, 'password': 'Correct-Horse-Battery-42', 'accept_terms': True},
                              content_type='application/json')
        self.assertEqual(ok.status_code, 200, ok.content)
        admin.refresh_from_db()
        self.assertTrue(admin.check_password('Correct-Horse-Battery-42'))

        # Once the password is set, the command won't overwrite it
        with self.assertRaises(CommandError):
            self.invite()

    def test_running_it_again_resends_while_unused(self):
        self.invite()
        output, message = self.invite()
        self.assertIn('sent again', output)
        self.assertEqual(User.objects.filter(email='ops@example.test').count(), 1)

    def test_says_plainly_when_the_email_fails_and_shows_the_link(self):
        out = StringIO()
        with mock.patch('django.core.mail.EmailMultiAlternatives.send', side_effect=OSError('connection closed')),                 self.captureOnCommitCallbacks(execute=True):
            call_command('create_admin', '--email', 'ops@example.test', '--invite', stdout=out)
        output = out.getvalue()
        self.assertIn('could NOT be sent', output)
        self.assertNotIn('invitation sent', output)
        self.assertIn('/welcome?token=', output)
        self.assertTrue(User.objects.filter(email='ops@example.test', role=User.Role.ADMIN).exists())

    def test_refuses_an_email_that_belongs_to_another_account(self):
        User.objects.create_user(username='s@example.test', email='s@example.test', password='x', role=User.Role.STUDENT)
        with self.assertRaises(CommandError):
            self.invite('s@example.test')


class RemoveDemoAccountsCommandTests(TestCase):
    def setUp(self):
        for email in ('student@unipact.com', 'cybercorp@test.com', 'company_3_4821@example.com'):
            User.objects.create_user(username=email, email=email, password='x')
        User.objects.create_user(username='real@corp.com', email='real@corp.com', password='x')

    def test_lists_without_deleting_by_default(self):
        out = StringIO()
        call_command('remove_demo_accounts', stdout=out)
        self.assertIn('Found 3 demo account(s)', out.getvalue())
        self.assertEqual(User.objects.count(), 4)

    def test_deletes_only_demo_accounts_with_yes(self):
        call_command('remove_demo_accounts', '--yes', stdout=StringIO())
        self.assertEqual(list(User.objects.values_list('email', flat=True)), ['real@corp.com'])


class SeedScriptGuardTests(TestCase):
    @override_settings(IS_PRODUCTION=True)
    def test_seed_scripts_refuse_to_run_in_production(self):
        with self.assertRaises(ImproperlyConfigured):
            refuse_in_production('create_seed_users.py')
        with self.assertRaises(ImproperlyConfigured):
            call_command('seed_data', stdout=StringIO())

    def test_allowed_locally(self):
        refuse_in_production('create_seed_users.py')  # no error in development


class OnboardCohortCommandTests(TestCase):
    def setUp(self):
        import tempfile
        self.temp_dir = tempfile.TemporaryDirectory()
        self.json_path = os.path.join(self.temp_dir.name, 'cohort.json')
        self.csv_path = os.path.join(self.temp_dir.name, 'credentials.csv')
        self.valid_data = {
            'students': [
                {
                    'email': 'student.test@um.edu.my',
                    'full_name': 'Test Student',
                    'university': 'Universiti Malaya (UM)',
                    'major': 'CS',
                    'domain_focus': 'SOFTWARE_DEV',
                    'skills': ['Python', 'Django'],
                    'bio': 'Passionate builder',
                }
            ],
            'companies': [
                {
                    'email': 'client.test@startup.my',
                    'company_name': 'Test Startup Sdn Bhd',
                    'tier': 'PRO',
                    'industry': 'FinTech',
                    'campaign': {
                        'title': 'Test FinTech MVP',
                        'type': 'SOFTWARE_DEVELOPMENT',
                        'budget': 2000.00,
                        'description': 'Build test dashboard',
                        'requirements': ['Auth', 'Dashboard'],
                    }
                }
            ]
        }
        with open(self.json_path, 'w', encoding='utf-8') as f:
            json.dump(self.valid_data, f)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_missing_file_raises_error(self):
        with self.assertRaises(CommandError):
            call_command('onboard_cohort', '--file', 'non_existent_file.json')

    def test_dry_run_does_not_modify_database(self):
        out = StringIO()
        call_command('onboard_cohort', '--file', self.json_path, '--dry-run', stdout=out)
        self.assertIn('[DRY-RUN]', out.getvalue())
        self.assertFalse(User.objects.filter(email='student.test@um.edu.my').exists())
        self.assertFalse(User.objects.filter(email='client.test@startup.my').exists())

    def test_full_cohort_creation_and_credentials_export(self):
        out = StringIO()
        call_command(
            'onboard_cohort',
            '--file', self.json_path,
            '--credentials-output', self.csv_path,
            stdout=out
        )
        self.assertIn('[SUCCESS] Cohort Onboarding Completed!', out.getvalue())

        # Verify Student
        student_user = User.objects.get(email='student.test@um.edu.my')
        self.assertEqual(student_user.role, User.Role.STUDENT)
        self.assertTrue(student_user.is_verified)
        # Admin-collected addresses need no confirmation link, or the cohort couldn't accept offers
        self.assertTrue(student_user.email_verified)
        self.assertIsNotNone(student_user.terms_accepted_at)
        self.assertEqual(student_user.student_profile.full_name, 'Test Student')
        self.assertEqual(student_user.student_profile.verification_status, 'VERIFIED')

        # Verify Company & Campaign
        company_user = User.objects.get(email='client.test@startup.my')
        self.assertEqual(company_user.role, User.Role.COMPANY)
        self.assertTrue(company_user.is_verified)
        self.assertTrue(company_user.email_verified)
        self.assertEqual(company_user.company_profile.company_name, 'Test Startup Sdn Bhd')
        self.assertEqual(company_user.company_profile.verification_status, 'VERIFIED')

        # Verify Campaign
        from campaigns.models import Campaign
        camp = Campaign.objects.get(title='Test FinTech MVP')
        self.assertEqual(camp.company, company_user.company_profile)
        self.assertEqual(camp.status, Campaign.Status.OPEN)
        self.assertEqual(float(camp.budget), 2000.00)

        # Verify Credentials CSV
        self.assertTrue(os.path.exists(self.csv_path))
        with open(self.csv_path, 'r', encoding='utf-8') as f:
            reader = list(csv.DictReader(f))
            self.assertEqual(len(reader), 2)
            self.assertEqual(reader[0]['Email'], 'student.test@um.edu.my')
            self.assertTrue(student_user.check_password(reader[0]['Temporary Password']))
            self.assertEqual(reader[1]['Email'], 'client.test@startup.my')
            self.assertTrue(company_user.check_password(reader[1]['Temporary Password']))

    def test_invalid_data_raises_error(self):
        bad_data = {'students': [{'email': 'not-an-email', 'full_name': 'Bad'}]}
        bad_json = os.path.join(self.temp_dir.name, 'bad.json')
        with open(bad_json, 'w', encoding='utf-8') as f:
            json.dump(bad_data, f)

        with self.assertRaises(CommandError):
            call_command('onboard_cohort', '--file', bad_json)

