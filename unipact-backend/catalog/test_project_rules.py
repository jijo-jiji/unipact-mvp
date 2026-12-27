"""Project rules admins can change: free revisions, how long the chat stays open, the smallest budget and the usual milestones."""
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from campaigns.messaging import closes_at
from campaigns.models import Campaign
from catalog import site_settings
from payments import documents, quotations
from payments.models import Quotation
from users.models import CompanyProfile, User


class ProjectRulesTests(TestCase):
    def setUp(self):
        def person(role, email):
            return User.objects.create_user(username=email, email=email, password='x', role=role, email_verified=True)
        self.admin, self.owner = person('ADMIN', 'a@x.test'), person('COMPANY', 'c@x.test')
        self.company = CompanyProfile.objects.create(user=self.owner, company_name='Kedai', verification_status='VERIFIED')

    def api(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def save(self, **data):
        return self.api(self.admin).patch('/api/catalog/settings/', data, format='json')

    def project(self, **extra):
        return Campaign.objects.create(company=self.company, title='Shop site', description='d', budget=Decimal('500'), **extra)

    def quote(self, campaign):
        return Quotation.objects.create(campaign=campaign, line_items=[{'description': 'x', 'quantity': '1', 'unit_price': '500'}],
                                        total=Decimal('500'), valid_until=timezone.localdate() + timedelta(days=7))

    def accept(self, quotation):
        response = self.api(self.owner).post(f'/api/payments/quotations/{quotation.pk}/accept/', {'accepted_name': 'Ali'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)

    # --- free revisions -----------------------------------------------------

    def test_a_client_gets_the_rounds_the_quotation_was_sent_with(self):
        campaign = self.project()
        quotation = self.quote(campaign)
        self.assertEqual(self.save(free_revisions=4).status_code, 200)
        quotations.send(quotation)
        self.save(free_revisions=2)
        quotation.refresh_from_db()
        self.assertIn('includes 4 rounds of minor revisions', ' '.join(quotations.terms_of(quotation)))
        self.accept(quotation)
        self.assertEqual(campaign.milestones.get().max_revisions, 4)
        # An admin changing the plan afterwards doesn't take the promised rounds away
        self.api(self.admin).post(f'/api/campaigns/{campaign.pk}/milestones/plan/', {'milestones': [
            {'title': 'One', 'percentage': 50}, {'title': 'Two', 'percentage': 50}]}, format='json')
        self.assertEqual([m.max_revisions for m in campaign.milestones.all()], [4, 4])

    def test_a_package_with_its_own_number_keeps_it_and_the_quotation_says_so(self):
        campaign = self.project(package_lines=[{'name': 'Edit', 'revisions': 1, 'quantity': '1'}, {'name': 'Rush', 'revisions': 9, 'is_addon': True, 'quantity': '1'}])
        self.save(free_revisions=3)
        self.assertEqual(quotations.package_revisions(campaign), 1)
        self.assertIn('includes 1 round of minor revisions', ' '.join(quotations.terms_of(self.quote(campaign))))

    def test_quotations_sent_before_this_setting_still_say_two(self):
        quotation = self.quote(self.project())
        Quotation.objects.filter(pk=quotation.pk).update(status='SENT')
        self.save(free_revisions=5)
        quotation.refresh_from_db()
        text = ' '.join(quotations.terms_of(quotation))
        self.assertIn('includes 2 rounds of minor revisions', text)
        self.assertNotIn('{', text)

    def test_it_cannot_go_below_what_the_client_agreement_promises(self):
        self.assertEqual(self.save(free_revisions=1).status_code, 400)

    def test_a_proposal_keeps_the_number_it_was_written_with(self):
        data = {'investment': []}
        self.save(free_revisions=3)
        documents._prepare_proposal(data, None, None)
        self.save(free_revisions=6)
        self.assertEqual(data['revisions'], 3)

    # --- chat, budget -------------------------------------------------------

    def test_chat_days(self):
        done = timezone.now()
        campaign = self.project(status=Campaign.Status.COMPLETED, completed_at=done)
        self.assertEqual(closes_at(campaign), done + timedelta(days=30))
        self.save(chat_days=60)
        self.assertEqual(closes_at(campaign), done + timedelta(days=60))

    def test_the_smallest_budget_is_for_clients_custom_projects_only(self):
        def post(user, budget, **extra):
            return self.api(user).post('/api/campaigns/', {'title': 'Logo', 'description': 'd', 'type': 'DIGITAL_MARKETING', 'budget': budget, **extra}, format='json')
        self.assertEqual(post(self.owner, 99).status_code, 400)
        made = post(self.owner, 100)
        self.assertEqual(made.status_code, 201, made.data)
        self.save(min_budget=250)
        refused = post(self.owner, 249)
        self.assertIn('RM 250', str(refused.data['budget']))
        self.assertEqual(post(self.admin, 50, client_user_id=self.owner.pk).status_code, 201)
        # Nor can the client post at the minimum and lower it afterwards; other changes to an older project still work
        url = f"/api/campaigns/{made.data['id']}/"
        self.assertEqual(self.api(self.owner).patch(url, {'budget': 10}, format='json').status_code, 400)
        self.assertEqual(self.api(self.owner).patch(url, {'title': 'New logo', 'budget': '100.00'}, format='json').status_code, 200)

    def test_volunteer_projects_have_no_minimum(self):
        CompanyProfile.objects.filter(pk=self.company.pk).update(org_type='NGO')
        self.owner.refresh_from_db()
        response = self.api(self.owner).post('/api/campaigns/', {'title': 'Beach', 'description': 'd', 'type': 'DIGITAL_MARKETING', 'budget': 0,
                                                                'is_volunteer': True}, format='json')
        self.assertEqual(response.status_code, 201, response.data)

    # --- usual milestones ---------------------------------------------------

    def test_milestones_are_tidied(self):
        self.assertEqual(self.save(milestones_software=' Design  30 \n\nPhase 2: build – 50 %\nLaunch: 20%').status_code, 200)
        self.assertEqual(site_settings.get('milestones_software'), ['Design: 30%', 'Phase 2: build: 50%', 'Launch: 20%'])

    def test_milestones_that_do_not_work_are_refused(self):
        for value, why in (('Design: 40%\nBuild: 50%', '90%'), ('Everything: 100%', 'two'), ('Design\nBuild: 100%', 'share'),
                           ('A: 0%\nB: 100%', 'share'), ('', 'two'), (5, 'two')):
            response = self.save(milestones_marketing=value)
            self.assertEqual(response.status_code, 400, value)
            self.assertIn(why, str(response.data['milestones_marketing']), value)

    def test_forms_get_the_public_rules(self):
        data = APIClient().get('/api/catalog/options/').data
        self.assertEqual((data['free_revisions'], data['chat_days'], data['min_budget']), (2, 30, 100))
        self.assertNotIn('milestones_software', data)
