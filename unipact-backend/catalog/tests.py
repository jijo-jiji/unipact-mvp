from decimal import Decimal

from django.core import mail
from django.test import TestCase
from rest_framework.test import APIClient

from campaigns.models import Campaign, Milestone
from campaigns.utils import campaign_escrow
from payments.models import Quotation, Transaction
from users.models import CompanyProfile, StudentProfile, SystemLog, User
from . import pricing, site_settings
from .models import Package


class CatalogTests(TestCase):
    def setUp(self):
        def person(role, email):
            return User.objects.create_user(username=email, email=email, password='x', role=role, email_verified=True)
        self.admin, self.owner, self.student_user = person('ADMIN', 'a@x.test'), person('COMPANY', 'c@x.test'), person('STUDENT', 's@x.test')
        self.company = CompanyProfile.objects.create(user=self.owner, company_name='Kedai', verification_status='VERIFIED')
        self.student = StudentProfile.objects.create(user=self.student_user, full_name='Ali', university='UM', domain_focus='MARKETING',
                                                     verification_status='VERIFIED')

    def api(self, user=None):
        client = APIClient()
        if user:
            client.force_authenticate(user)
        return client

    def package(self, name):
        return Package.objects.get(name=name)

    def post_project(self, user=None, packages=(('Photoshoot', 4),), **extra):
        return self.api(user or self.owner).post('/api/campaigns/', {
            'title': 'Birthday', 'packages': [{'id': self.package(n).pk, 'quantity': q} for n, q in packages],
            'answers': [{'question': 'Event date', 'answer': '1 Jan 2027'}], **extra}, format='json')

    # --- pricing ---

    def test_client_price_is_the_talent_rate_plus_the_percentage(self):
        self.assertEqual(pricing.prices(Package(talent_rate=Decimal('100')))['client'][0], Decimal('140.00'))
        self.assertEqual(pricing.prices(self.package('Short video edit: Standard')),
                         {'client': (Decimal('112.00'), Decimal('126.00')), 'talent': (Decimal('80.00'), Decimal('90.00'))})

    def test_existing_client_prices_stay_and_work_back_to_the_talent(self):
        self.assertEqual(pricing.prices(self.package('Photoshoot'))['talent'][0], Decimal('46.43'))
        self.assertEqual(pricing.prices(self.package('Bronze'))['talent'][0], Decimal('714.29'))

    def test_an_admin_can_change_the_percentage_and_one_package(self):
        res = self.api(self.admin).patch('/api/catalog/settings/', {'markup_percent': '50'}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(pricing.prices(self.package('Banner'))['client'][0], Decimal('120.00'))
        self.assertTrue(SystemLog.objects.filter(message__contains='40 to 50').exists())
        banner = self.package('Banner')
        res = self.api(self.admin).patch(f'/api/catalog/packages/{banner.pk}/', {'markup_percent': '25'}, format='json')
        self.assertEqual(res.data['price']['client'][0], '100.00')

    # --- who sees what ---

    def test_clients_never_see_talent_rates(self):
        Package.objects.filter(name='Banner').update(show_to_clients=False)
        res = self.api(self.owner).get('/api/catalog/packages/')
        self.assertNotIn('talent', str(res.data))
        self.assertNotIn('Banner', [p['name'] for p in res.data])
        self.assertEqual(self.api(self.student_user).get('/api/catalog/packages/').status_code, 403)
        self.assertEqual(self.api().get('/api/catalog/packages/').status_code, 401)

    def test_only_admins_change_anything(self):
        pk = self.package('Banner').pk
        for user in (self.owner, self.student_user):
            api = self.api(user)
            self.assertEqual(api.get('/api/catalog/settings/').status_code, 403)
            self.assertEqual(api.patch('/api/catalog/settings/', {'markup_percent': 1}, format='json').status_code, 403)
            self.assertEqual(api.post('/api/catalog/packages/', {}, format='json').status_code, 403)
            self.assertEqual(api.patch(f'/api/catalog/packages/{pk}/', {}, format='json').status_code, 403)
            self.assertEqual(api.delete(f'/api/catalog/packages/{pk}/').status_code, 403)

    def test_options_are_public_but_pricing_is_not(self):
        res = self.api().get('/api/catalog/options/')
        self.assertIn('Universiti Malaya (UM)', res.data['universities'])
        self.assertNotIn('markup_percent', res.data)

    def test_settings_are_checked(self):
        api = self.api(self.admin)
        for bad in ({'markup_percent': '-1'}, {'markup_percent': 'x'}, {'markup_percent': '1.234'}, {'quotation_valid_days': '1.5'},
                    {'quotation_valid_days': 0}, {'universities': []}, {'nope': 1}):
            self.assertEqual(api.patch('/api/catalog/settings/', bad, format='json').status_code, 400, bad)
        api.patch('/api/catalog/settings/', {'skills': ['Editing', ' editing ', '', 'Drone']}, format='json')
        self.assertEqual(site_settings.get('skills'), ['Editing', 'Drone'])

    # --- projects ---

    def test_a_client_orders_a_package(self):
        res = self.post_project(budget='1')  # the browser's price is ignored
        self.assertEqual(res.status_code, 201, res.data)
        campaign = Campaign.objects.get()
        self.assertEqual((campaign.budget, campaign.talent_pay, campaign.type), (Decimal('260.00'), Decimal('185.72'), 'DIGITAL_MARKETING'))
        self.assertEqual(campaign.required_skills, ['Photography'])
        for secret in ('talent', 'student_pool', 'fee_percent', '185.72'):
            self.assertNotIn(secret, str(res.data))
        quotation = Quotation.objects.get()
        self.assertEqual((quotation.status, quotation.total, quotation.client_needs), ('DRAFT', Decimal('260.00'), 'Event tentative'))
        self.assertIn('Paid ad campaigns', quotation.excluded)
        self.assertEqual(self.api(self.owner).get(f'/api/campaigns/{campaign.pk}/').data['quotations'], [])

    def test_small_jobs_and_percentage_add_ons(self):
        res = self.post_project(packages=(('Social media post', 1), ('Rush delivery', 1)))
        self.assertEqual(res.status_code, 201, res.data)
        campaign = Campaign.objects.get()
        self.assertEqual((campaign.budget, campaign.talent_pay), (Decimal('117.60'), Decimal('84.00')))  # 84 + 40%, 60 + 40%

    def test_packages_that_cannot_be_ordered(self):
        self.assertEqual(self.post_project(packages=(('Rush delivery', 1),)).status_code, 400)
        self.assertEqual(self.post_project(packages=(('Photoshoot', 0),)).status_code, 400)
        self.assertEqual(self.post_project(packages=(('Bronze', '1.5'),)).status_code, 400)
        Package.objects.filter(name='Photoshoot').update(is_active=False)
        self.assertEqual(self.post_project().status_code, 400)
        Package.objects.filter(name='Photoshoot').update(is_active=True, show_to_clients=False)
        self.assertEqual(self.post_project().status_code, 400)
        self.assertEqual(self.post_project(self.admin, client_user_id=self.owner.pk).status_code, 201)
        self.assertIn(self.post_project(self.student_user).status_code, (400, 403))
        self.assertEqual(Campaign.objects.count(), 1)  # only the admin's

    def test_priced_on_request_needs_a_budget(self):
        Package.objects.create(name='Custom app', group='Software', category='SOFTWARE_DEVELOPMENT')
        self.assertEqual(self.post_project(packages=(('Custom app', 1),)).status_code, 400)
        res = self.post_project(packages=(('Custom app', 1),), budget='3000')
        self.assertEqual((res.status_code, res.data['budget'], Quotation.objects.count()), (201, '3000.00', 0))

    def test_changing_a_price_leaves_projects_alone(self):
        self.post_project()
        Package.objects.update(client_price=999)
        site = self.api(self.admin).patch('/api/catalog/settings/', {'markup_percent': '90'}, format='json')
        self.assertEqual(site.status_code, 200)
        campaign = Campaign.objects.get()
        self.assertEqual((campaign.budget, campaign.student_pool()), (Decimal('260.00'), Decimal('185.72')))

    def test_a_monthly_package_repeats_once_at_todays_price(self):
        self.post_project(packages=(('Bronze', 1),))
        first = Campaign.objects.get()
        Package.objects.filter(name='Bronze').update(client_price=1100)
        res = self.api(self.owner).post(f'/api/campaigns/{first.pk}/repeat/')
        self.assertEqual((res.status_code, res.data['title'], res.data['budget']), (201, 'Birthday (month 2)', '1100.00'))
        self.assertEqual(self.api(self.owner).post(f'/api/campaigns/{first.pk}/repeat/').status_code, 400)
        res = self.api(self.admin).post(f"/api/campaigns/{res.data['id']}/repeat/")
        self.assertEqual(res.data['title'], 'Birthday (month 3)')
        self.assertEqual(self.api(self.student_user).post(f'/api/campaigns/{first.pk}/repeat/').status_code, 403)
        self.post_project()
        self.assertEqual(self.api(self.owner).post(f'/api/campaigns/{Campaign.objects.latest("id").pk}/repeat/').status_code, 400)

    # --- the money, all the way through ---

    def test_the_talent_get_exactly_their_rate(self):
        campaign = Campaign.objects.create(company=self.company, title='T', description='d', type='DIGITAL_MARKETING', budget=1, status='OPEN',
                                           markup_percent=40)
        res = self.api(self.admin).post('/api/payments/quotations/', {
            'campaign_id': campaign.pk, 'send': True, 'payment_terms': 'MILESTONES', 'discount': '3.33',
            'milestones': [{'title': 'A', 'percentage': '33.33'}, {'title': 'B', 'percentage': '33.33'}, {'title': 'C', 'percentage': '33.34'}],
            'line_items': [{'description': 'x', 'quantity': '1', 'unit_price': '140', 'talent_rate': '100'}]}, format='json')
        self.assertEqual((res.status_code, res.data['talent_pay']), (201, '100.00'), res.data)
        seen = self.api(self.owner).post(f"/api/payments/quotations/{res.data['id']}/accept/", {'accepted_name': 'Siti Ali'}, format='json')
        self.assertEqual(seen.status_code, 200, seen.data)
        self.assertNotIn('talent', str(seen.data))
        campaign.refresh_from_db()
        self.assertEqual((campaign.budget, campaign.student_pool()), (Decimal('136.67'), Decimal('100.00')))
        # Each milestone's payment covers exactly that milestone, with no cent missing
        campaign.payment_structure = 'MILESTONE'
        from campaigns.billing import milestone_fees
        need = Decimal('0')
        for milestone, fee in milestone_fees(campaign):
            Transaction.objects.create(company=self.company, related_campaign=campaign, amount=fee, transaction_type='PROJECT_FEE', status='SUCCESS')
            need += milestone.amount
            self.assertEqual(campaign_escrow(campaign)['collected'], need)
        self.assertEqual(need, Decimal('100.00'))

    def test_talent_cannot_be_paid_more_than_the_client_pays(self):
        campaign = Campaign.objects.create(company=self.company, title='T', description='d', type='DIGITAL_MARKETING', budget=100, status='OPEN')
        res = self.api(self.admin).post('/api/payments/quotations/', {'campaign_id': campaign.pk, 'discount': '50', 'line_items': [
            {'description': 'x', 'quantity': '1', 'unit_price': '140', 'talent_rate': '100'}]}, format='json')
        self.assertEqual(res.status_code, 400)
        res = self.api(self.admin).patch(f'/api/campaigns/{campaign.pk}/', {'talent_pay': '100.01'}, format='json')
        self.assertEqual(res.status_code, 400)
        res = self.api(self.admin).patch(f'/api/campaigns/{campaign.pk}/', {'talent_pay': '60'}, format='json')
        self.assertEqual((res.status_code, res.data['student_pool']), (200, '60.00'))
        self.assertEqual(self.api(self.owner).patch(f'/api/campaigns/{campaign.pk}/', {'talent_pay': '1'}, format='json').status_code, 403)

    def test_each_side_sees_only_its_own_money(self):
        campaign = Campaign.objects.create(company=self.company, title='T', description='d', type='DIGITAL_MARKETING', budget=140, status='IN_PROGRESS',
                                           talent_pay=100, is_match_finalized=True)
        campaign.assigned_students.add(self.student)
        Milestone.objects.create(campaign=campaign, title='All', percentage=100, amount=100, status='SUBMITTED')
        url = f'/api/campaigns/{campaign.pk}/'
        client, student, admin = (self.api(u).get(url).data for u in (self.owner, self.student_user, self.admin))
        self.assertEqual((client['budget'], client['milestones'][0]['amount']), ('140.00', '140.00'))
        self.assertNotIn('student_pool', client)
        self.assertEqual((student['student_pool'], student['milestones'][0]['amount']), ('100.00', '100.00'))
        self.assertNotIn('budget', student)
        self.assertEqual((admin['budget'], admin['student_pool'], admin['service_fee_percent']), ('140.00', '100.00', '28.57'))
        # Approving: short of money, then paid
        review = f"{url}milestones/{campaign.milestones.get().pk}/review/"
        res = self.api(self.owner).post(review, {'action': 'approve'}, format='json')
        self.assertEqual((res.status_code, res.data['required']), (402, Decimal('140.00')))
        Transaction.objects.create(company=self.company, related_campaign=campaign, amount=140, transaction_type='PROJECT_FEE', status='SUCCESS')
        res = self.api(self.owner).post(review, {'action': 'approve'}, format='json')
        self.assertEqual((res.status_code, res.data['payouts'], res.data['milestone']['amount']), (200, [], '140.00'), res.data)
        self.assertEqual(campaign.payouts.get().amount, Decimal('100.00'))
        self.assertEqual(self.api(self.owner).get(url).data['escrow']['released'], Decimal('140.00'))

    def test_projects_from_before_keep_the_old_rule(self):
        campaign = Campaign.objects.create(company=self.company, title='Old', description='d', type='DIGITAL_MARKETING', budget=1000, status='OPEN')
        self.assertEqual(campaign.student_pool(), Decimal('900.00'))

    def test_the_offer_email_shows_team_pay_not_the_client_price(self):
        from unipact_backend import notifications
        campaign = Campaign.objects.create(company=self.company, title='T', description='d', type='DIGITAL_MARKETING', budget=140, talent_pay=100)
        with self.captureOnCommitCallbacks(execute=True):
            notifications.match_offered(campaign, [self.student])
        body = mail.outbox[-1].body
        self.assertIn('RM 100', body)
        self.assertNotIn('140', body)
