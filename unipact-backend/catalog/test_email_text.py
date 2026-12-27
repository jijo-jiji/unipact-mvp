"""The email wording and reminder times admins can change."""
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace as Obj
from unittest.mock import patch

from django.core import mail
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from campaigns.models import Campaign
from catalog import email_text, site_settings
from payments.models import Payout
from payments.payouts import send_payout_reminders
from unipact_backend import notifications
from users.models import CompanyProfile, StudentProfile, SystemLog, User


class EmailTextTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username='a@x.test', email='a@x.test', password='x', role='ADMIN', email_verified=True)

    def save(self, user=None, **data):
        client = APIClient()
        client.force_authenticate(user or self.admin)
        return client.patch('/api/catalog/settings/', data, format='json')

    def refused(self, why, **data):
        response = self.save(**data)
        self.assertEqual(response.status_code, 400, data)
        self.assertIn(why, str(response.data[next(iter(data))]))

    def payout(self, **extra):
        return Obj(student=Obj(user=Obj(email='s@x.test'), full_name='Aina', has_bank_details=True), campaign=Obj(title='{amount} shop'),
                   amount='90.00', bank_account_number='12345678', bank_name='Maybank', transfer_reference='R1', paid_at=None, **extra)

    def test_new_words_are_used_in_the_next_email(self):
        self.assertEqual(self.save(email_payout_subject='Your pay for {project}', email_payout='Hi {name}!\n\n{amount} is on its way.').status_code, 200)
        with self.captureOnCommitCallbacks(execute=True):
            notifications.payout_released(self.payout())
        email = mail.outbox[0]
        # A project whose name looks like one of our words is left alone
        self.assertEqual(email.subject, 'Your pay for {amount} shop | UniPact')
        self.assertIn('Hi Aina!\n\nRM 90.00 is on its way.', email.body)
        self.assertIn('Maybank', email.body)  # the details stay whatever the text says
        self.assertTrue(SystemLog.objects.filter(message__contains='“Payout sent to talent: subject”: new wording').exists())

    def test_words_that_do_not_work_are_refused(self):
        self.refused('Only {name} and {project} and {amount}', email_payout='Hi {student}')
        self.refused('curly brackets', email_payout='Hi {name')
        self.refused('Take out', email_welcome_client='Hi {name}')
        self.refused('empty', email_payout_subject=' ')
        self.refused('one line', email_payout_subject='a\nb')
        self.refused('too long', email_payout='x' * 1001)

    def test_only_admins_and_never_in_public(self):
        client = User.objects.create_user(username='c@x.test', email='c@x.test', password='x', role='COMPANY', email_verified=True)
        self.assertEqual(self.save(client, email_payout='Mine').status_code, 403)
        self.assertFalse([k for k in APIClient().get('/api/catalog/options/').data if k.startswith(('email_', 'reminder_'))])

    def test_the_originals_pass_their_own_checks(self):
        for key in email_text.EMAILS:
            self.assertEqual(site_settings.clean(key, site_settings.default(key)), site_settings.default(key), key)

    # --- times --------------------------------------------------------------

    def test_payout_reminder_goes_out_when_admins_say(self):
        company = CompanyProfile.objects.create(
            user=User.objects.create_user(username='c@x.test', email='c@x.test', password='x', role='COMPANY'), company_name='Acme')
        student = StudentProfile.objects.create(
            user=User.objects.create_user(username='s@x.test', email='s@x.test', password='x', role='STUDENT'), full_name='Aina', university='UM')
        campaign = Campaign.objects.create(company=company, title='Shop', budget=Decimal('500'))
        payout = Payout.objects.create(student=student, campaign=campaign, amount=Decimal('90'))
        monday = timezone.datetime(2026, 3, 2, 4, tzinfo=timezone.get_fixed_timezone(0))
        Payout.objects.filter(pk=payout.pk).update(created_at=monday)
        thursday = monday + timedelta(days=3, hours=20)  # three working days later
        self.assertEqual(send_payout_reminders(now=thursday), 0)
        self.save(reminder_payout_days=5)
        self.assertEqual(send_payout_reminders(now=thursday), 1)
        self.assertEqual(send_payout_reminders(now=thursday), 0)  # once each
        self.refused('from 1 to 6', reminder_payout_days=7)

    def test_message_emails_name_the_time_admins_set(self):
        for minutes, said in ((60, 'emails an hour'), (120, 'emails every 2 hours'), (45, 'emails every 45 minutes')):
            self.save(reminder_chat_minutes=minutes)
            with patch.object(notifications, 'send_email') as send:
                notifications.project_message(Obj(title='Shop'), Obj(email='c@x.test'), 'Aina', 'Hi', '/x')
            self.assertIn(said, send.call_args.kwargs['note'])
        self.refused('from 15 to 1440', reminder_chat_minutes=5)
