"""The Play Store / App Store app: token sign-in and deleting an account from inside the app."""
from decimal import Decimal

from django.core import mail
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from campaigns.models import Campaign
from campus.models import CampusRole, OrgUnit, PilotAccess, RoleAssignment
from payments.models import Payout
from unipact_backend.testing import student_signup
from users.models import CompanyProfile, StudentProfile, User

STRONG = 'Blue-Kettle-Run-88'
NATIVE = {'HTTP_X_UNIPACT_CLIENT': 'native'}


def student(email='aina@s.unikl.edu.my'):
    user = User.objects.create_user(username=email, email=email, password=STRONG, role=User.Role.STUDENT,
                                    email_verified=True)
    StudentProfile.objects.create(user=user, full_name='Aina Sofea', university='UniKL MIIT', bio='Hello',
                                  whatsapp_number='+60123456789', bank_name='Maybank', bank_account_number='1234567890')
    return user


class NativeSignInTests(APITestCase):
    def setUp(self):
        self.user = student()

    def login(self, **headers):
        return self.client.post(reverse('login'), {'email': self.user.email, 'password': STRONG}, format='json', **headers)

    def test_the_website_gets_cookies_only(self):
        res = self.login()
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertNotIn('X-UniPact-Access', res)
        self.assertIn('access_token', res.cookies)

    def test_the_app_gets_tokens_and_uses_them_as_bearer(self):
        res = self.login(**NATIVE)
        tokens = {'access': res['X-UniPact-Access'], 'refresh': res['X-UniPact-Refresh']}
        self.client.cookies.clear()
        me = self.client.get(reverse('me'), HTTP_AUTHORIZATION=f'Bearer {tokens["access"]}')
        self.assertEqual(me.status_code, status.HTTP_200_OK)
        self.assertEqual(me.data['email'], self.user.email)

        # Refresh with the token in the body (the app has no cookie)
        refreshed = self.client.post(reverse('token_refresh'), {'refresh': tokens['refresh']}, format='json', **NATIVE)
        self.assertEqual(refreshed.status_code, status.HTTP_200_OK)
        self.assertTrue(refreshed['X-UniPact-Access'])
        # ...but only for the app: a body token from a web page is ignored
        self.client.cookies.clear()
        web = self.client.post(reverse('token_refresh'), {'refresh': tokens['refresh']}, format='json')
        self.assertEqual(web.status_code, status.HTTP_401_UNAUTHORIZED)

        # Signing out tells the app to forget its tokens
        out = self.client.post(reverse('logout'), **NATIVE)
        self.assertEqual(out['X-UniPact-Signed-Out'], '1')

    def test_every_sign_in_path_hands_the_app_its_tokens(self):
        res = self.client.post(reverse('register_student'), {
            'email': 'new@s.unikl.edu.my', 'password': STRONG, 'full_name': 'New Student', 'university': 'UniKL MIIT',
            'accept_terms': 'true', **student_signup()}, format='json', **NATIVE)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertTrue(res['X-UniPact-Access'])


class DeleteAccountTests(APITestCase):
    def setUp(self):
        self.user = student()
        self.client.force_authenticate(self.user)
        self.url = reverse('delete_account')

    def test_deleting_anonymises_and_signs_out_for_good(self):
        miit = OrgUnit.objects.create(name='MIIT', short_name='MIIT', kind=OrgUnit.Kind.CAMPUS)
        RoleAssignment.objects.create(user=self.user, role=CampusRole.MEMBER, unit=miit)
        PilotAccess.objects.create(campus=miit, email=self.user.email)
        self.assertEqual(self.client.get(self.url).data, {'can_delete': True, 'blockers': []})

        self.assertEqual(self.client.post(self.url, {'password': 'wrong'}).status_code, status.HTTP_400_BAD_REQUEST)
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(self.url, {'password': STRONG})
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        self.user.refresh_from_db()
        profile = self.user.student_profile
        self.assertFalse(self.user.is_active)
        self.assertFalse(self.user.has_usable_password())
        self.assertTrue(self.user.email.endswith('@deleted.unipact.invalid'))
        self.assertEqual(profile.full_name, 'Deleted user')
        self.assertEqual((profile.bio, profile.whatsapp_number), ('', ''))
        self.assertIsNone(profile.bank_account_number)
        self.assertFalse(RoleAssignment.objects.current().filter(user=self.user).exists())
        self.assertFalse(PilotAccess.objects.exists())
        self.assertEqual(mail.outbox[-1].to, ['aina@s.unikl.edu.my'])
        # The old email can't sign in
        self.client.force_authenticate(None)
        login = self.client.post(reverse('login'), {'email': 'aina@s.unikl.edu.my', 'password': STRONG}, format='json')
        self.assertEqual(login.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_not_while_money_or_work_is_outstanding(self):
        company_user = User.objects.create_user(username='co@x.my', email='co@x.my', password=STRONG, role=User.Role.COMPANY)
        company = CompanyProfile.objects.create(user=company_user, company_name='Co')
        project = Campaign.objects.create(company=company, title='Site', description='x', budget=Decimal('1000'),
                                          status=Campaign.Status.IN_PROGRESS)
        project.assigned_students.add(self.user.student_profile)
        Payout.objects.create(campaign=project, student=self.user.student_profile, amount=900)

        data = self.client.get(self.url).data
        self.assertFalse(data['can_delete'])
        self.assertEqual(len(data['blockers']), 2)
        res = self.client.post(self.url, {'password': STRONG})
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

        self.client.force_authenticate(company_user)
        self.assertIn('project in progress', self.client.get(self.url).data['blockers'][0])

    def test_admins_are_not_deleted_from_the_app(self):
        admin = User.objects.create_superuser(username='a@x.my', email='a@x.my', password=STRONG, role=User.Role.ADMIN)
        self.client.force_authenticate(admin)
        self.assertEqual(self.client.post(self.url, {'password': STRONG}).status_code, status.HTTP_409_CONFLICT)
