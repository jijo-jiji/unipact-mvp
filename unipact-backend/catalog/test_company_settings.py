"""UniPact's own details as admin settings: what new documents print, what old ones keep, and the bank account's safeguards."""
from decimal import Decimal

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from campaigns.models import Campaign
from catalog import site_settings
from payments import documents, issuer, quotations
from payments.invoices import invoicing_enabled, issue_project_invoice
from payments.models import IssuedDocument, Quotation
from payments import pdf
from unittest import mock
from users.models import CompanyProfile, SystemLog, User

SERVER = dict(UNIPACT_BANK_NAME='Maybank', UNIPACT_BANK_ACCOUNT_NAME='UNIPACT', UNIPACT_BANK_ACCOUNT_NUMBER='514012345678',
              SUPPORT_EMAIL='support@unipact.test', UNIPACT_CONTACT_EMAIL='', UNIPACT_CONTACT_PHONE='', INVOICE_ISSUER_ADDRESS='Old Street',
              INVOICE_DUE_DAYS=7)


@override_settings(**SERVER)
class CompanySettingsTests(TestCase):
    def setUp(self):
        def person(role, email):
            return User.objects.create_user(username=email, email=email, password='x', role=role, email_verified=True)
        self.admin, self.other, self.owner = person('ADMIN', 'a@x.test'), person('ADMIN', 'b@x.test'), person('COMPANY', 'c@x.test')
        self.company = CompanyProfile.objects.create(user=self.owner, company_name='Kedai', verification_status='VERIFIED')

    def save(self, user=None, **data):
        client = APIClient()
        client.force_authenticate(user or self.admin)
        return client.patch('/api/catalog/settings/', data, format='json')

    def project(self):
        return Campaign.objects.create(company=self.company, title='Shoot', description='d', budget=Decimal('500'), deadline=timezone.localdate())

    def printed(self, draw):
        """Everything written into a PDF, as text."""
        written, real = [], pdf.p
        with mock.patch.object(pdf, 'p', side_effect=lambda text, *a, **k: written.append(str(text)) or real(text, *a, **k)), \
                mock.patch.object(pdf, 'bullets', side_effect=lambda items, *a, **k: written.extend(map(str, items)) or []):
            self.assertTrue(draw().startswith(b'%PDF'))
        return '\n'.join(written)

    def test_the_server_values_are_used_until_an_admin_changes_them(self):
        self.assertEqual(issuer.current(), {
            'company_address': 'Old Street', 'contact_email': 'support@unipact.test', 'contact_phone': '',
            'bank_name': 'Maybank', 'bank_account_name': 'UNIPACT', 'bank_account_number': '514012345678'})

    def test_only_admins_can_change_them(self):
        self.assertEqual(self.save(self.owner, company_address='Mine').status_code, 403)

    def test_a_new_address_is_on_new_invoices_and_not_on_old_ones(self):
        old, _ = issue_project_invoice(self.project(), Decimal('500'))
        self.assertEqual(self.save(company_address=' New  Road \n\n 50300 KL ', contact_phone='+60 12-345 6789').status_code, 200)
        new, _ = issue_project_invoice(self.project(), Decimal('500'))
        from payments.invoices import render_invoice_pdf
        was, now = self.printed(lambda: render_invoice_pdf(old)), self.printed(lambda: render_invoice_pdf(new))
        self.assertIn('Old Street', was)
        self.assertNotIn('New Road', was)
        self.assertIn('New Road\n50300 KL', now)
        self.assertIn('+60 12-345 6789', now)

    def test_an_invoice_from_before_copies_were_kept_prints_the_original_details(self):
        invoice, _ = issue_project_invoice(self.project(), Decimal('500'))
        invoice.issuer = {}
        self.save(company_address='New Road')
        from payments.invoices import render_invoice_pdf
        self.assertIn('Old Street', self.printed(lambda: render_invoice_pdf(invoice)))

    def test_due_days(self):
        self.save(invoice_due_days='14')
        invoice, _ = issue_project_invoice(self.project(), Decimal('500'))
        self.assertEqual((invoice.due_date - timezone.localdate()).days, 14)
        self.assertEqual(self.save(invoice_due_days='91').status_code, 400)

    def test_quotation_terms_are_fixed_when_it_is_sent(self):
        def quote():
            return Quotation.objects.create(campaign=self.project(), line_items=[{'description': 'x', 'quantity': '1', 'unit_price': '500'}],
                                            total=Decimal('500'), milestones=[{'title': 'All', 'percentage': '100'}],
                                            valid_until=timezone.localdate())
        sent, draft = quote(), quote()
        quotations.send(sent)
        before_copies = quote()
        Quotation.objects.filter(pk=before_copies.pk).update(status='SENT')
        self.save(quotation_terms='Pay first.\nBe kind.', company_address='New Road')
        for quotation, new in ((sent, False), (draft, True), (before_copies, False)):
            quotation.refresh_from_db()
            text = self.printed(lambda: quotations.render_quotation_pdf(quotation))
            self.assertEqual('Be kind.' in text, new)
            self.assertEqual('New Road' in text, new)
            self.assertEqual(site_settings.QUOTATION_TERMS[-1] in text, not new)

    def test_an_issued_document_keeps_its_details(self):
        document = IssuedDocument(kind='statement', number='X-1', issuer=issuer.current(), data={})
        self.save(company_address='New Road')
        with mock.patch.object(documents, 'render', side_effect=lambda *a: issuer.details()['company_address']):
            self.assertEqual(documents.render_issued(document), 'Old Street')
        self.assertEqual(issuer.details()['company_address'], 'New Road')

    # --- the bank account ---------------------------------------------------

    def test_the_account_number_must_be_typed_twice(self):
        for again in ({}, {'confirm_account_number': '999999999'}):
            response = self.save(bank_account_number='1234567890', **again)
            self.assertEqual(response.status_code, 400)
            self.assertIn('confirm_account_number', response.data)
        self.assertEqual(self.save(bank_name='CIMB').status_code, 400)  # the bank alone matters just as much
        self.assertEqual(issuer.current()['bank_account_number'], '514012345678')
        self.assertEqual(len(mail.outbox), 0)

    def test_a_change_is_logged_and_emailed_to_every_admin(self):
        old, _ = issue_project_invoice(self.project(), Decimal('500'))
        with self.captureOnCommitCallbacks(execute=True):
            response = self.save(bank_name='CIMB', bank_account_number='8001 2345-67', confirm_account_number='8001234567')
        self.assertEqual(response.status_code, 200)
        told = {address for message in mail.outbox for address in message.to + message.bcc}
        self.assertLessEqual({'a@x.test', 'b@x.test', 'support@unipact.test'}, told)
        for text in [m.body for m in mail.outbox] + [log.message for log in SystemLog.objects.filter(category='SECURITY')]:
            self.assertNotIn('8001234567', text)
            self.assertNotIn('514012345678', text)
        self.assertIn('****4567', mail.outbox[0].body)
        self.assertIn('****5678', mail.outbox[0].body)
        self.assertEqual(SystemLog.objects.filter(category='SECURITY', message__contains='bank account').count(), 2)
        new, _ = issue_project_invoice(self.project(), Decimal('500'))
        old.refresh_from_db()
        self.assertEqual((old.bank_account_number, new.bank_account_number, new.bank_name), ('514012345678', '8001234567', 'CIMB'))

    def test_saving_the_same_account_tells_nobody(self):
        self.assertEqual(self.save(bank_name='Maybank').status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(UNIPACT_BANK_NAME='', UNIPACT_BANK_ACCOUNT_NAME='', UNIPACT_BANK_ACCOUNT_NUMBER='')
    def test_the_first_bank_account_needs_all_three_parts(self):
        self.assertFalse(invoicing_enabled())
        self.assertEqual(self.save(bank_name='CIMB', confirm_account_number='').status_code, 400)
        self.assertEqual(self.save(bank_name='CIMB', bank_account_name='UNIPACT', bank_account_number='8001234567',
                                   confirm_account_number='8001234567').status_code, 200)
        self.assertTrue(invoicing_enabled())

    def test_wrong_values_are_refused(self):
        for key, value in (('contact_email', 'nope'), ('contact_phone', 'call me'), ('company_address', '  '), ('company_address', 5),
                           ('bank_account_number', '12ab567890'), ('bank_name', '')):
            response = self.save(**{key: value})
            self.assertEqual(response.status_code, 400, key)
            self.assertIn(key, response.data)

    def test_company_and_bank_details_are_not_public(self):
        self.assertFalse(set(issuer.KEYS) & set(APIClient().get('/api/catalog/options/').data))
