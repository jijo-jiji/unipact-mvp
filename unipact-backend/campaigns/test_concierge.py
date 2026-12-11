"""Concierge clients: UniPact's admins sign up a client from a WhatsApp chat or a call, post the project for
them, match the students and record the client's bank transfer, so the client never fills in a form."""
import shutil
import tempfile
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from campaigns.models import Campaign
from campaigns.test_match_offers import make_student
from payments.models import Transaction
from users.models import CompanyProfile, SystemLog, User

MEDIA = tempfile.mkdtemp()


def slip(name='slip.pdf', content=b'%PDF-1.4 transfer slip'):
    return SimpleUploadedFile(name, content, content_type='application/pdf')


@override_settings(MEDIA_ROOT=MEDIA)
class ConciergeClientTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.admin = User.objects.create_superuser(username='ops@unipact.my', email='ops@unipact.my',
                                                   password='Blue-Kettle-Run-88', role=User.Role.ADMIN)
        self.ali_user, self.ali = make_student('ali@siswa.my', 'Ali')

    # --- helpers -------------------------------------------------------
    def as_admin(self):
        self.client.force_authenticate(self.admin)

    def create_client(self, **extra):
        self.as_admin()
        data = {'role': 'COMPANY', 'email': 'boss@kedaikopi.my', 'company_name': 'Kedai Kopi Sdn Bhd',
                'contact_name': 'Encik Hafiz', 'contact_phone': '012-345 6789', **extra}
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse('admin_create_account'), data, format='json')

    def post_project(self, client_user_id, **extra):
        self.as_admin()
        data = {'client_user_id': client_user_id, 'title': 'Raya promo videos', 'description': 'Three TikTok videos',
                'type': 'DIGITAL_MARKETING', 'budget': '1500.00', **extra}
        return self.client.post(reverse('campaign_list_create'), data, format='json')

    def record_payment(self, campaign, amount='1500.00', **extra):
        self.as_admin()
        data = {'amount': amount, 'reference': 'IBG-778899', **extra}
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse('admin_record_client_payment', kwargs={'campaign_id': campaign.id}), data,
                                    format='multipart')

    # --- the client record ----------------------------------------------
    def test_admin_records_a_client_with_their_contact_person_and_no_invitation_yet(self):
        res = self.create_client(send_invitation=False)

        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertFalse(res.data['invitation_sent'])
        company = CompanyProfile.objects.get(user__email='boss@kedaikopi.my')
        self.assertEqual((company.contact_name, company.contact_phone), ('Encik Hafiz', '+60123456789'))
        self.assertEqual(mail.outbox, [], 'the client asked UniPact to handle everything, so no email yet')
        self.assertTrue(SystemLog.objects.filter(message__contains='no invitation sent yet').exists())

        # The admin can send it later, when the client wants to log in
        with self.captureOnCommitCallbacks(execute=True):
            sent = self.client.post(reverse('admin_resend_invitation', kwargs={'user_id': company.user_id}))
        self.assertEqual(sent.status_code, status.HTTP_200_OK)
        self.assertEqual([m.to for m in mail.outbox], [['boss@kedaikopi.my']])

    def test_the_invitation_is_still_sent_by_default(self):
        res = self.create_client(contact_phone='')
        self.assertTrue(res.data['invitation_sent'])
        self.assertEqual(len(mail.outbox), 1)

    def test_overseas_and_office_numbers_are_kept_in_international_form(self):
        self.create_client(contact_phone='+65 9123 4567')
        self.assertEqual(CompanyProfile.objects.get().contact_phone, '+6591234567')
        res = self.create_client(email='hr@other.my', contact_phone='12')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('contact_phone', res.data)

    def test_admin_corrects_the_contact_details_later(self):
        user_id = self.create_client().data['id']
        res = self.client.patch(reverse('admin_user_detail', kwargs={'user_id': user_id}),
                                {'contact_name': 'Puan Siti', 'contact_phone': '03-2161 1234'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.assertEqual((res.data['profile']['contact_name'], res.data['profile']['contact_phone']), ('Puan Siti', '+60321611234'))

    def test_clients_cannot_set_contact_details_at_sign_up(self):
        # Contact fields are read-only on the public sign-up serializer
        from users.serializers import CompanyProfileSerializer
        self.assertIn('contact_name', CompanyProfileSerializer.Meta.read_only_fields)

    # --- the project ----------------------------------------------------
    def test_admin_posts_a_project_for_a_client_who_never_logged_in(self):
        company = CompanyProfile.objects.get(user_id=self.create_client(send_invitation=False).data['id'])

        res = self.post_project(company.user_id, payment_structure='MANUAL', platform_fee_percent='0')

        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        campaign = Campaign.objects.get()
        self.assertEqual((campaign.company, campaign.status, campaign.budget), (company, 'OPEN', Decimal('1500.00')))
        # Billing levers are only changed from the billing settings, never on the way in
        self.assertEqual((campaign.payment_structure, campaign.platform_fee_percent), ('UPFRONT', None))
        self.assertTrue(SystemLog.objects.filter(message__contains="posted 'Raya promo videos' for Kedai Kopi Sdn Bhd").exists())

    def test_admin_must_say_which_client_the_project_is_for(self):
        student = self.ali_user.id  # an account, but not a client's
        for client in (None, 'abc', 9999, student):
            res = self.post_project(client)
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST, client)
            self.assertIn('client_user_id', res.data)
        self.assertFalse(Campaign.objects.exists())

    def test_only_an_ngo_can_have_an_unpaid_project(self):
        company = CompanyProfile.objects.get(user_id=self.create_client().data['id'])
        res = self.post_project(company.user_id, is_volunteer=True)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('is_volunteer', res.data)

    def test_no_project_for_a_blocked_client(self):
        user_id = self.create_client().data['id']
        User.objects.filter(pk=user_id).update(is_active=False)
        res = self.post_project(user_id)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_students_cannot_post_for_a_client(self):
        company = CompanyProfile.objects.get(user_id=self.create_client().data['id'])
        self.client.force_authenticate(self.ali_user)
        res = self.client.post(reverse('campaign_list_create'), {'client_user_id': company.user_id, 'title': 'x', 'description': 'y',
                                                                 'type': 'DIGITAL_MARKETING', 'budget': '100'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    # --- the bank transfer ----------------------------------------------
    def test_whole_concierge_job_from_whatsapp_to_started(self):
        company = CompanyProfile.objects.get(user_id=self.create_client(send_invitation=False).data['id'])
        campaign = Campaign.objects.get(pk=self.post_project(company.user_id).data['id'])

        self.as_admin()
        with self.captureOnCommitCallbacks(execute=True):
            matched = self.client.post(reverse('admin_matchmaking_assign', kwargs={'campaign_id': campaign.id}),
                                       {'student_ids': [self.ali.id], 'match_notes': 'Does great reels'}, format='json')
        self.assertEqual(matched.status_code, status.HTTP_200_OK, matched.data)
        self.client.force_authenticate(self.ali_user)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('respond_match_offer', kwargs={'campaign_id': campaign.id}), {'action': 'accept'}, format='json')
        self.as_admin()
        self.client.post(reverse('milestone_plan', kwargs={'campaign_id': campaign.id}),
                         {'milestones': [{'title': 'Delivery', 'percentage': 100}]}, format='json')

        yesterday = timezone.localdate() - timedelta(days=1)
        paid = self.record_payment(campaign, receipt=slip(), paid_on=yesterday.isoformat())
        self.assertEqual(paid.status_code, status.HTTP_201_CREATED, paid.data)
        tx = Transaction.objects.get()
        self.assertTrue(tx.receipt.name.startswith('payment_receipts/'))
        self.assertEqual(timezone.localtime(tx.paid_at).date(), yesterday)
        self.assertEqual(paid.data['escrow']['payments'][0]['has_receipt'], True)

        # Paid in full: the admin starts it on the client's behalf
        started = self.client.post(reverse('finalize_match', kwargs={'campaign_id': campaign.id}), {}, format='json')
        self.assertEqual(started.status_code, status.HTTP_200_OK, started.data)
        campaign.refresh_from_db()
        self.assertEqual(campaign.status, 'IN_PROGRESS')

    def test_receipt_is_optional_and_today_is_the_default_date(self):
        company = CompanyProfile.objects.get(user_id=self.create_client().data['id'])
        campaign = Campaign.objects.get(pk=self.post_project(company.user_id).data['id'])
        res = self.record_payment(campaign, amount='500.00')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        tx = Transaction.objects.get()
        self.assertFalse(tx.receipt)
        self.assertEqual(timezone.localtime(tx.paid_at).date(), timezone.localdate())
        self.assertFalse(res.data['escrow']['payments'][0]['has_receipt'])

    def test_bad_dates_and_files_are_refused_before_anything_is_recorded(self):
        company = CompanyProfile.objects.get(user_id=self.create_client().data['id'])
        campaign = Campaign.objects.get(pk=self.post_project(company.user_id).data['id'])
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        for extra in ({'paid_on': tomorrow}, {'paid_on': '31/12/2026'},
                      {'receipt': slip('slip.exe', b'MZ evil')}, {'receipt': slip('slip.docx', b'PK zip')}):
            res = self.record_payment(campaign, **extra)
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST, extra)
            self.assertIn('error', res.data)
        self.assertFalse(Transaction.objects.exists())

    def test_only_admins_and_the_paying_client_can_open_the_receipt(self):
        user_id = self.create_client().data['id']
        company = CompanyProfile.objects.get(user_id=user_id)
        campaign = Campaign.objects.get(pk=self.post_project(company.user_id).data['id'])
        self.record_payment(campaign, receipt=slip())
        url = reverse('payment_receipt', kwargs={'transaction_id': Transaction.objects.get().id})

        self.as_admin()
        self.assertEqual(self.client.get(url).status_code, status.HTTP_302_FOUND)
        self.client.force_authenticate(User.objects.get(pk=user_id))
        self.assertEqual(self.client.get(url).status_code, status.HTTP_302_FOUND)
        self.client.force_authenticate(self.ali_user)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)
        other = User.objects.create_user(username='x@y.my', email='x@y.my', password='Blue-Kettle-Run-88', role=User.Role.COMPANY)
        CompanyProfile.objects.create(user=other, company_name='Other')
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)


@override_settings(MEDIA_ROOT=MEDIA)
class IndividualClientTests(APITestCase):
    """Private clients, e.g. a parent booking a photographer for a birthday party: no company behind them."""

    def setUp(self):
        self.admin = User.objects.create_superuser(username='ops@unipact.my', email='ops@unipact.my',
                                                   password='Blue-Kettle-Run-88', role=User.Role.ADMIN)
        self.client.force_authenticate(self.admin)

    def create(self, **extra):
        data = {'role': 'COMPANY', 'org_type': 'INDIVIDUAL', 'email': 'aisyah.family@gmail.com',
                'company_name': 'Puan Aisyah', 'contact_phone': '019-876 5432', 'send_invitation': False, **extra}
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse('admin_create_account'), data, format='json')

    def test_admin_records_a_private_client_with_no_registration_number(self):
        res = self.create(registration_number='202603205508', verified=False)

        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        profile = CompanyProfile.objects.get()
        self.assertEqual((profile.org_type, profile.company_name, profile.registration_number), ('INDIVIDUAL', 'Puan Aisyah', ''))
        # A personal Gmail is normal for a private client, so it isn't flagged high risk
        self.assertEqual(profile.verification_status, 'PENDING_REVIEW')

    def test_their_birthday_shoot_is_posted_and_listed_as_an_individual(self):
        user_id = self.create().data['id']
        res = self.client.post(reverse('campaign_list_create'), {
            'client_user_id': user_id, 'title': "Adam's 5th birthday photos", 'description': 'Party at home, 3pm to 6pm',
            'type': 'DIGITAL_MARKETING', 'budget': '450.00'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        listed = self.client.get(reverse('admin_entities'), {'role': 'COMPANY'}).data['results'][0]
        self.assertEqual(listed['details'], 'Individual')

    def test_people_cannot_sign_themselves_up_as_a_private_client(self):
        self.client.force_authenticate(None)
        res = self.client.post(reverse('register_company'), {
            'email': 'me@gmail.com', 'password': 'Blue-Kettle-Run-88', 'company_name': 'Me', 'org_type': 'INDIVIDUAL',
            'accept_terms': True}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('org_type', res.data)
        self.assertFalse(User.objects.filter(email='me@gmail.com').exists())
