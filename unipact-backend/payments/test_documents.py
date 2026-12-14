"""UniPact's templates as documents: numbering, quotation extras, invoices per milestone, receipts and the Documents tab."""
import os
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from campaigns.models import Campaign, Milestone
from payments import documents, pdf, statements
from payments.invoices import issue_project_invoice, render_invoice_pdf, request_bank_transfer, settle_invoices
from payments.models import Invoice, IssuedDocument, Quotation, Transaction
from payments.quotations import render_quotation_pdf
from payments.receipts import invoice_paid_by, render_receipt_pdf
from users.models import CompanyProfile, User

STRONG = 'Blue-Kettle-Run-88'
BANK = dict(UNIPACT_BANK_NAME='Maybank', UNIPACT_BANK_ACCOUNT_NAME='UNIPACT DIGITAL SOLUTIONS', UNIPACT_BANK_ACCOUNT_NUMBER='514012345678',
            SUPPORT_EMAIL='support@unipact.test')
SAMPLES = os.environ.get('DOCUMENT_SAMPLES_DIR')  # set it to keep the PDFs these tests draw, to look at them


def keep(name, content):
    if SAMPLES:
        with open(os.path.join(SAMPLES, f'{name}.pdf'), 'wb') as f:
            f.write(content)


@override_settings(MOCK_PAYMENTS_ENABLED=False, **BANK)
class DocumentTestCase(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='ops@unipact.my', email='ops@unipact.my', password=STRONG, role=User.Role.ADMIN)
        self.client_user = User.objects.create_user(username='fin@acme.my', email='fin@acme.my', password=STRONG, role=User.Role.COMPANY, email_verified=True)
        self.company = CompanyProfile.objects.create(
            user=self.client_user, company_name='Acme & Sons Sdn Bhd', verification_status='VERIFIED', registration_number='202603205508',
            address='12 Jalan Contoh\n50000 Kuala Lumpur', contact_name='Farah Aziz', contact_phone='+60123456789')
        self.campaign = Campaign.objects.create(company=self.company, title='Booking <site>', description='Take bookings online', type='SOFTWARE_DEVELOPMENT',
                                                budget=Decimal('1000.00'), status=Campaign.Status.MATCHED)
        self.year = timezone.localdate().year
        self.client.force_authenticate(self.admin)

    def by_milestone(self, *percentages):
        self.campaign.payment_structure = Campaign.PaymentStructure.MILESTONE
        self.campaign.save()
        return [Milestone.objects.create(campaign=self.campaign, step_number=i, title=f'Part {i}', percentage=p, amount=0)
                for i, p in enumerate(percentages, start=1)]

    def pay(self, amount, **extra):
        tx = Transaction.objects.create(company=self.company, related_campaign=self.campaign, amount=Decimal(amount), reference='MBB 1', paid_at=timezone.now(),
                                        transaction_type='PROJECT_FEE', status='SUCCESS', provider=extra.pop('provider', 'MANUAL'), **extra)
        settle_invoices(self.campaign)
        return tx


class NumberingTests(DocumentTestCase):
    def test_quotations_and_invoices_share_one_series_that_starts_after_the_hand_written_ones(self):
        from payments.numbering import filename, next_number
        with self.settings(DOCUMENT_NUMBER_STARTS={f'UP-{self.year}': 101}):
            self.assertEqual([next_number('UP'), next_number('UP'), next_number('UP-RC')],
                             [f'UP-{self.year}-101', f'UP-{self.year}-102', f'UP-RC-{self.year}-001'])
        self.assertEqual(next_number('UNIPACT/NDA'), f'UNIPACT/NDA/{self.year}/001')
        self.assertEqual(filename('UNIPACT/NDA/2026/001'), 'UNIPACT-NDA-2026-001.pdf')

    def test_amounts_in_words(self):
        for value, words in (('1250.50', 'one thousand two hundred and fifty and sen fifty'), ('1005', 'one thousand and five'),
                             ('21', 'twenty-one'), ('0.05', 'zero and sen five'), ('2000000', 'two million'), ('100', 'one hundred')):
            self.assertEqual(pdf.ringgit_in_words(value), f'Ringgit Malaysia {words} only')


class QuotationTemplateTests(DocumentTestCase):
    def write(self, **fields):
        return self.client.post(reverse('quotation_create'), {'campaign_id': self.campaign.id, 'line_items': [
            {'description': 'Website', 'details': '• Five pages\n\n- Mobile friendly', 'quantity': '1', 'unit_price': '900'},
            {'description': 'Photos', 'quantity': '2', 'unit_price': '100'}], **fields}, format='json')

    def test_details_discount_scope_and_thirty_days(self):
        self.campaign.status = Campaign.Status.OPEN
        self.campaign.save()
        res = self.write(discount='100', included='Design\nTraining', excluded='Hosting', prepared_by='Aisyah',
                         payment_terms='MILESTONES', milestones=[{'title': 'Design', 'percentage': '40'}, {'title': 'Launch', 'percentage': '60'}])
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertEqual((res.data['total'], res.data['discount'], res.data['prepared_by']), ('1000.00', '100.00', 'Aisyah'))
        self.assertEqual(res.data['line_items'][0]['details'], 'Five pages\nMobile friendly')
        self.assertEqual(res.data['valid_until'], (timezone.localdate() + timedelta(days=30)).isoformat())
        keep('quotation', render_quotation_pdf(Quotation.objects.get()))
        self.assertIn('discount', self.write(discount='1100').data)

    def test_two_projects_can_have_drafts_at_the_same_time(self):
        self.assertEqual(self.write().status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.write().status_code, status.HTTP_201_CREATED)

    def test_a_quotation_written_before_the_template_can_still_be_drawn(self):
        old = Quotation.objects.create(campaign=self.campaign, line_items=[{'description': 'Site', 'quantity': '1', 'unit_price': '1000.00'}],
                                       total=1000, scope_notes='As agreed', valid_until=timezone.localdate())
        self.assertTrue(render_quotation_pdf(old).startswith(b'%PDF'))


class InvoiceTemplateTests(DocumentTestCase):
    def test_the_invoice_repeats_the_accepted_quotation(self):
        Quotation.objects.create(campaign=self.campaign, number='UP-2026-900', status='ACCEPTED', responded_at=timezone.now(), po_number='PO-7', discount=100, total=1000,
                                 valid_until=timezone.localdate(), line_items=[{'description': 'Site', 'details': 'Five pages', 'quantity': '1', 'unit_price': '1100.00'}])
        invoice, _ = issue_project_invoice(self.campaign, Decimal('1000.00'))
        self.assertEqual((invoice.quotation_number, invoice.po_number, invoice.discount, invoice.line_items[0]['details']), ('UP-2026-900', 'PO-7', 100, 'Five pages'))
        self.assertIn('Jalan Contoh', invoice.bill_to_address)
        keep('invoice', render_invoice_pdf(invoice))

    def test_a_part_payment_shows_as_paid_in_advance(self):
        issue_project_invoice(self.campaign, Decimal('1000.00'))
        self.pay('400.00')
        invoice, _ = issue_project_invoice(self.campaign, Decimal('600.00'))
        self.assertEqual((invoice.amount, invoice.paid_in_advance, invoice.gross), (600, 400, 1000))
        self.assertEqual(Invoice.objects.filter(status='VOID').count(), 1)
        keep('invoice-part', render_invoice_pdf(invoice))

    def test_each_milestone_gets_its_own_invoice_even_at_the_same_price(self):
        first, second = self.by_milestone(50, 50)
        one = request_bank_transfer(self.campaign, Decimal('500.00'))
        self.assertEqual((one.milestone, one.description), (first, 'Milestone 1: Part 1'))
        self.pay('500.00')
        one.refresh_from_db()
        self.assertEqual(one.status, Invoice.Status.PAID)  # settled by its own milestone, not the whole project

        first.status = Milestone.Status.APPROVED
        first.save()
        two = request_bank_transfer(self.campaign, Decimal('500.00'))
        self.assertNotEqual(one.pk, two.pk)
        self.assertEqual((two.milestone, two.paid_in_advance, len(two.line_items)), (second, 0, 1))

    def test_a_milestone_paid_online_first_is_listed_as_paid_in_advance(self):
        first, _ = self.by_milestone(40, 60)
        self.pay('400.00', provider='TOYYIBPAY')
        first.status = Milestone.Status.APPROVED
        first.save()
        invoice = request_bank_transfer(self.campaign, Decimal('600.00'))
        self.assertEqual((len(invoice.line_items), invoice.paid_in_advance, invoice.amount), (2, 400, 600))


class ReceiptTests(DocumentTestCase):
    def record(self, amount):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse('admin_record_client_payment', kwargs={'campaign_id': self.campaign.id}), {'amount': amount, 'reference': 'MBB 123'})

    def test_the_client_is_emailed_a_numbered_receipt_they_can_download_again(self):
        invoice, _ = issue_project_invoice(self.campaign, Decimal('1000.00'))
        res = self.record('1000.00')
        tx = Transaction.objects.get()
        self.assertEqual(tx.receipt_number, f'UP-RC-{self.year}-001')
        self.assertTrue(res.data['transaction']['has_official_receipt'])
        email = next(m for m in mail.outbox if m.to == ['fin@acme.my'] and 'receipt' in m.subject.lower())
        self.assertEqual(email.attachments[0][0], f'{tx.receipt_number}.pdf')
        self.assertEqual(invoice_paid_by(tx), invoice)
        keep('receipt', render_receipt_pdf(tx))

        url = reverse('official_receipt_pdf', kwargs={'transaction_id': tx.id})
        self.client.force_authenticate(self.client_user)
        self.assertEqual(self.client.get(url)['Content-Type'], 'application/pdf')
        stranger = User.objects.create_user(username='x@x.my', email='x@x.my', password=STRONG, role=User.Role.COMPANY, email_verified=True)
        CompanyProfile.objects.create(user=stranger, company_name='X')
        self.client.force_authenticate(stranger)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

    def test_sandbox_and_demo_payments_never_get_a_receipt(self):
        for tx in (self.pay('1.00', provider='TOYYIBPAY', is_test=True), self.pay('1.00', provider='MOCK')):
            self.assertEqual(self.client.get(reverse('official_receipt_pdf', kwargs={'transaction_id': tx.id})).status_code, status.HTTP_404_NOT_FOUND)


class StatementTests(DocumentTestCase):
    def totals(self):
        today = timezone.localdate()
        return statements.statement(self.company, today - timedelta(days=1), today + timedelta(days=400))

    def test_invoices_payments_and_credit_notes_add_up(self):
        issue_project_invoice(self.campaign, Decimal('1000.00'))
        self.pay('400.00')
        invoice, _ = issue_project_invoice(self.campaign, Decimal('600.00'))  # replaces the first one
        found = self.totals()
        self.assertEqual((found['total'], found['ageing']['older']), ('600.00', '600.00'))
        IssuedDocument.objects.create(kind='CREDIT_NOTE', number='CN', company=self.company, party_name='A', amount=100, issued_on=timezone.localdate(),
                                      data={'reason': 'Overcharge', 'settlement': 'HELD'})
        self.assertEqual(self.totals()['total'], '500.00')

    def test_fees_paid_online_without_an_invoice_leave_nothing_owed(self):
        self.pay('1000.00', provider='TOYYIBPAY')
        self.assertEqual(Decimal(self.totals()['total']), 0)

    def test_only_overdue_invoices_are_reminded_about_with_what_is_left(self):
        invoice, _ = issue_project_invoice(self.campaign, Decimal('1000.00'))
        self.assertEqual(statements.overdue_invoices(self.company), [])
        Invoice.objects.update(due_date=timezone.localdate() - timedelta(days=5))
        self.pay('300.00')
        [overdue] = statements.overdue_invoices(self.company)
        self.assertEqual((overdue['number'], overdue['days'], Decimal(overdue['amount'])), (invoice.number, 5, 700))


class DocumentsTabTests(DocumentTestCase):
    ITEMS = [{'description': 'Overcharge', 'details': 'Part 1', 'quantity': '1', 'unit_price': '200'}]
    # What the form can't know, for each kind
    ANSWERS = {
        'STATEMENT': {}, 'REMINDER': {'level': 'FINAL', 'signer_name': 'Aisyah'},
        'CREDIT_NOTE': {'reason': 'Overcharged', 'items': ITEMS, 'signer_name': 'Aisyah'},
        'PURCHASE_ORDER': {'party_name': 'Cetak Cepat', 'items': ITEMS, 'other_charges': '10'},
        'PROPOSAL': {'summary': 'A site.', 'solution': 'We build it.', 'deliverables': [{'deliverable': 'Site', 'description': 'Takes bookings'}], 'excluded': 'Hosting',
                     'past_results': 'A club site', 'signer_name': 'Aisyah'},
        'CHANGE_REQUEST': {'requested_by': 'Farah', 'change': 'Add a blog', 'scope_effect': 'One more page', 'timeline_value': '+ 5 working days', 'cost_value': 'RM 200.00'},
        'HANDOVER': {'deliverables': [{'deliverable': 'Site', 'status': 'Accepted', 'remarks': 'acme.my'}], 'documents': 'User guide', 'password_method': 'a phone call',
                     'accounts': [{'system': 'Domain', 'login': 'registrar', 'in_client_name': 'Yes', 'handed_to': 'Farah'}],
                     'warranty_from': '2026-12-01', 'warranty_to': '2026-12-31'},
        'NDA': {'owner_names': 'Owner One', 'purpose': 'discuss a software project.'}, 'PARTNERSHIP': {'owner_names': 'Owner One'},
        'LOI': {'title': 'Talent Pool', 'purpose': 'Give students work.', 'scope': 'Talent pool\nTraining', 'party_provides': 'An advisor'},
        'MOU': {'owner_names': 'Owner One', 'party_does': 'Promote it', 'party_coordinator': 'Dr A', 'unipact_coordinator': 'Aisyah', 'financial_notes': 'Pilot at no cost.'},
        'LETTER': {'subject': 'Meeting', 'body': 'First part.\n\nSecond part.', 'signer_name': 'Aisyah'},
    }

    def setUp(self):
        super().setUp()
        self.invoice, _ = issue_project_invoice(self.campaign, Decimal('1000.00'))
        Invoice.objects.update(due_date=timezone.localdate() - timedelta(days=40))

    def body(self, kind, **answers):
        chosen = {'kind': kind, 'company_id': self.company.id, 'campaign_id': self.campaign.id}
        if documents.KINDS[kind]['client'] == 'none':
            chosen = {'kind': kind}
        res = self.client.get(reverse('document_prefill'), chosen)
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        values = {**res.data['values'], **self.ANSWERS[kind], **answers}
        if kind == 'CREDIT_NOTE':
            values.setdefault('invoice_number', res.data['options']['invoice_number'][0][0])
        return {**chosen, 'data': values}

    def issue(self, kind, **answers):
        return self.client.post(reverse('document_list'), self.body(kind, **answers), format='json')

    def test_every_kind_can_be_previewed_issued_and_downloaded(self):
        self.assertEqual(set(self.ANSWERS), set(documents.KINDS))
        for kind in documents.KINDS:
            with self.subTest(kind=kind):
                before = IssuedDocument.objects.count()
                preview = self.client.post(reverse('document_preview'), self.body(kind), format='json')
                self.assertEqual(preview.status_code, status.HTTP_200_OK, getattr(preview, 'data', ''))
                self.assertEqual(IssuedDocument.objects.count(), before)
                res = self.issue(kind)
                self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
                self.assertTrue(res.data['number'].endswith('001'))
                content = self.client.get(reverse('document_pdf', kwargs={'document_id': res.data['id']})).content
                self.assertTrue(content.startswith(b'%PDF'))
                keep(kind.lower(), content)
        self.assertEqual(len(self.client.get(reverse('document_list')).data), len(documents.KINDS))

    def test_a_credit_note_cannot_be_more_than_the_invoice_and_cancelling_frees_it(self):
        item = {'description': 'Refund', 'quantity': '1', 'unit_price': '800'}
        first = self.issue('CREDIT_NOTE', items=[item])
        self.assertEqual(Decimal(first.data['amount']), 800)
        self.assertIn('200.00', str(self.issue('CREDIT_NOTE', items=[item]).data['items']))
        self.client.post(reverse('document_cancel', kwargs={'document_id': first.data['id']}))
        self.assertEqual(self.issue('CREDIT_NOTE', items=[item]).status_code, status.HTTP_201_CREATED)

    def test_forgotten_placeholders_and_missing_answers_are_caught(self):
        self.assertIn('[purpose of letter]', str(self.issue('LETTER', body='I am writing to [purpose of letter].').data['body']))
        self.assertIn('purpose', self.issue('NDA', purpose='').data)
        self.assertFalse(IssuedDocument.objects.exists())

    def test_the_signer_and_owner_names_are_remembered(self):
        self.issue('NDA', signer_name='Aisyah', signer_position='Director')
        values = self.client.get(reverse('document_prefill'), {'kind': 'PARTNERSHIP'}).data['values']
        self.assertEqual((values['owner_names'], values['signer_position']), ('Owner One', 'Director'))

    def test_emailing_sends_the_pdf_once_asked(self):
        document = self.issue('STATEMENT').data
        self.assertEqual(mail.outbox, [])
        url = reverse('document_email', kwargs={'document_id': document['id']})
        self.assertEqual(self.client.post(url, {'email': 'nope'}).status_code, status.HTTP_400_BAD_REQUEST)
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(url, {'email': 'fin@acme.my'})
        self.assertEqual(res.data['emailed_to'], 'fin@acme.my')
        self.assertEqual(mail.outbox[0].attachments[0][0], f"{document['number']}.pdf")

    def test_only_admins_and_only_the_clients_own_projects(self):
        other = CompanyProfile.objects.create(user=User.objects.create_user(username='b@b.my', email='b@b.my', password=STRONG, role=User.Role.COMPANY), company_name='B')
        self.assertEqual(self.client.get(reverse('document_prefill'), {'kind': 'NDA', 'company_id': other.id, 'campaign_id': self.campaign.id}).status_code,
                         status.HTTP_404_NOT_FOUND)
        self.client.force_authenticate(self.client_user)
        for name in ('document_list', 'document_kinds', 'document_prefill'):
            self.assertEqual(self.client.get(reverse(name)).status_code, status.HTTP_403_FORBIDDEN)
