"""Outreach page tests. Made-up data only: the repository is public."""
from datetime import timedelta
from urllib.parse import unquote

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from users.models import User

from .models import OutreachItem
from .views import locked_items

TOKEN = 'test-token-' + 'x' * 40
OWNERS = {'first@example.test': 'AZIZI', 'second@example.test': 'NAQIIB'}
Status = OutreachItem.Status


def item_data(key='lead:aaa', **overrides):
    return {
        'key': key, 'kind': 'LEAD', 'company': 'Example Trading', 'note_path': 'Leads/Example.md',
        'owner': 'NAQIIB', 'day': 2, 'offer': 'C-B', 'channel': 'WHATSAPP', 'phone': '60123456789', 'link': '',
        'message': 'Hi there, a short test message.', **overrides,
    }


def make_item(key='lead:aaa', **overrides):
    return OutreachItem.objects.create(**item_data(key, **overrides))


@override_settings(OUTREACH_SYNC_TOKEN=TOKEN, OUTREACH_OWNERS=OWNERS)
class OutreachTestCase(APITestCase):
    def setUp(self):
        self.admin = self.user('first@example.test', User.Role.ADMIN, first_name='Ali')
        self.other_admin = self.user('second@example.test', User.Role.ADMIN, first_name='Nur')
        self.unknown_admin = self.user('third@example.test', User.Role.ADMIN)

    def user(self, email, role, **extra):
        return User.objects.create_user(username=email, email=email, password='pw', role=role, **extra)

    def sync(self, method, name, body=None, token=TOKEN):
        headers = {'HTTP_AUTHORIZATION': f'Bearer {token}'} if token else {}
        return getattr(self.client, method)(reverse(name), body, format='json', **headers)


class AccessTests(OutreachTestCase):
    def people_calls(self):
        item = make_item()
        return [
            ('get', reverse('outreach_items')), ('get', reverse('outreach_summary')),
            ('get', reverse('outreach_item', args=[item.pk])), ('patch', reverse('outreach_item', args=[item.pk])),
            ('post', reverse('outreach_sent', args=[item.pk])), ('post', reverse('outreach_stop', args=[item.pk])),
            ('post', reverse('outreach_undo', args=[item.pk])),
        ]

    def test_students_and_companies_are_refused_and_anonymous_must_log_in(self):
        calls = self.people_calls()
        for role in (User.Role.STUDENT, User.Role.COMPANY, User.Role.CLUB):
            self.client.force_authenticate(self.user(f'{role.lower()}@example.test', role))
            for method, url in calls:
                self.assertEqual(getattr(self.client, method)(url, {}, format='json').status_code, 403, (role, url))
        self.client.force_authenticate(None)
        for method, url in calls:
            self.assertEqual(getattr(self.client, method)(url, {}, format='json').status_code, 401, url)
        self.assertEqual(OutreachItem.objects.get().status, Status.OPEN)

    def test_sync_refuses_without_the_right_token_and_changes_nothing(self):
        make_item()
        body = {'items': [item_data('lead:new')]}
        self.assertEqual(self.sync('put', 'outreach_sync_items', body, token=None).status_code, 401)
        self.assertEqual(self.sync('put', 'outreach_sync_items', body, token='wrong' * 10).status_code, 401)
        # A signed-in admin's cookie does not open the sync endpoints either
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.sync('put', 'outreach_sync_items', body, token=None).status_code, 401)
        self.client.force_authenticate(None)
        with override_settings(OUTREACH_SYNC_TOKEN=''):
            self.assertEqual(self.sync('put', 'outreach_sync_items', body).status_code, 503)
            self.assertEqual(self.sync('get', 'outreach_sync_results').status_code, 503)
        with override_settings(OUTREACH_SYNC_TOKEN='short-token'):
            self.assertEqual(self.sync('put', 'outreach_sync_items', body, token='short-token').status_code, 503)
        self.assertEqual(self.sync('post', 'outreach_sync_ack', {'keys': ['lead:aaa']}, token='nope').status_code, 401)
        self.assertEqual(list(OutreachItem.objects.values_list('key', 'status')), [('lead:aaa', Status.OPEN)])


class SyncTests(OutreachTestCase):
    def test_upsert_creates_updates_open_keeps_sent_and_withdraws_missing(self):
        open_item = make_item('lead:open', message='Old text')
        sent = make_item('lead:sent', status=Status.SENT, sent_at=timezone.now())
        make_item('lead:gone')
        body = {'items': [
            item_data('lead:open', message='New text', day=5),
            item_data('lead:sent', message='Changed in the vault'),
            item_data('partner:new', kind='PARTNER', owner='AKIF', day=None),
        ]}
        response = self.sync('put', 'outreach_sync_items', body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'created': 1, 'updated': 1, 'withdrawn': 1, 'skipped': []})
        open_item.refresh_from_db()
        sent.refresh_from_db()
        self.assertEqual((open_item.message, open_item.day), ('New text', 5))
        self.assertEqual((sent.status, sent.message), (Status.SENT, 'Hi there, a short test message.'))
        self.assertEqual(OutreachItem.objects.get(key='lead:gone').status, Status.WITHDRAWN)
        self.assertEqual(OutreachItem.objects.get(key='partner:new').status, Status.OPEN)

        # Same list again: nothing to do
        again = self.sync('put', 'outreach_sync_items', body).json()
        self.assertEqual((again['created'], again['updated'], again['withdrawn']), (0, 0, 0))

    def test_a_withdrawn_item_listed_again_reopens(self):
        make_item('lead:back', status=Status.WITHDRAWN, message='Old')
        data = self.sync('put', 'outreach_sync_items', {'items': [item_data('lead:back', message='New')]}).json()
        self.assertEqual(data['updated'], 1)
        item = OutreachItem.objects.get(key='lead:back')
        self.assertEqual((item.status, item.message), (Status.OPEN, 'New'))

    def test_invalid_items_are_skipped_and_reported_the_rest_are_saved(self):
        kept = make_item('lead:bad-now')
        body = {'items': [
            item_data('lead:good'),
            {k: v for k, v in item_data().items() if k != 'key'},
            item_data('lead:bad-owner', owner='SOMEONE'),
            item_data('lead:long', message='a' * 2001),
            item_data('lead:bad-now', phone='', link=''),
            item_data('lead:good'),
            'not an item',
        ]}
        response = self.sync('put', 'outreach_sync_items', body)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['created'], 1)
        self.assertEqual([s['key'] for s in data['skipped']], ['', 'lead:bad-owner', 'lead:long', 'lead:bad-now', 'lead:good', ''])
        self.assertTrue(all(s['reason'] for s in data['skipped']))
        # An item that is invalid this time is left alone, not withdrawn
        kept.refresh_from_db()
        self.assertEqual(kept.status, Status.OPEN)
        self.assertEqual(set(OutreachItem.objects.values_list('key', flat=True)), {'lead:good', 'lead:bad-now'})

    def test_too_many_items_or_wrong_shape_is_refused(self):
        self.assertEqual(self.sync('put', 'outreach_sync_items', {'items': [item_data(f'k{i}') for i in range(501)]}).status_code, 400)
        self.assertEqual(self.sync('put', 'outreach_sync_items', {'nope': []}).status_code, 400)
        self.assertEqual(OutreachItem.objects.count(), 0)

    def test_results_list_only_unacknowledged_sent_and_stopped_then_ack_clears_them(self):
        make_item('lead:open')
        sent = make_item('lead:sent')
        make_item('lead:stopped')
        make_item('lead:old', status=Status.SENT, sent_at=timezone.now(), acknowledged_at=timezone.now())
        self.client.force_authenticate(self.other_admin)
        self.client.post(reverse('outreach_sent', args=[sent.pk]), {'note': 'wants a call Friday'}, format='json')
        self.client.post(reverse('outreach_stop', args=[OutreachItem.objects.get(key='lead:stopped').pk]))
        self.client.force_authenticate(None)

        results = self.sync('get', 'outreach_sync_results').json()['results']
        self.assertEqual({r['key']: r['status'] for r in results}, {'lead:sent': 'SENT', 'lead:stopped': 'STOPPED'})
        sent_row = next(r for r in results if r['key'] == 'lead:sent')
        self.assertEqual((sent_row['acted_by_name'], sent_row['note']), ('Nur', 'wants a call Friday'))

        ack = self.sync('post', 'outreach_sync_ack', {'keys': ['lead:sent', 'lead:stopped', 'lead:open']})
        self.assertEqual(ack.json(), {'acknowledged': 2})
        self.assertEqual(self.sync('get', 'outreach_sync_results').json()['results'], [])
        self.assertEqual(OutreachItem.objects.get(key='lead:open').acknowledged_at, None)


class PeopleTests(OutreachTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(self.admin)
        self.item = make_item()

    def act(self, action, item=None, **body):
        return self.client.post(reverse(f'outreach_{action}', args=[(item or self.item).pk]), body, format='json')

    def test_sent_is_idempotent_and_records_who(self):
        first = self.act('sent')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()['status'], 'SENT')
        self.item.refresh_from_db()
        sent_at = self.item.sent_at
        self.assertEqual(self.item.acted_by, self.admin)
        self.client.force_authenticate(self.other_admin)
        self.assertEqual(self.act('sent').status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual((self.item.sent_at, self.item.acted_by), (sent_at, self.admin))

    def test_stop_works_from_open_and_sent_and_reaches_the_vault_again(self):
        self.assertEqual(self.act('stop').json()['status'], 'STOPPED')
        other = make_item('lead:bbb')
        self.act('sent', other)
        OutreachItem.objects.filter(pk=other.pk).update(acknowledged_at=timezone.now())
        self.assertEqual(self.act('stop', other, note='replied STOP').json()['status'], 'STOPPED')
        other.refresh_from_db()
        self.assertIsNone(other.acknowledged_at)  # the vault gets the stop on its next run
        self.assertEqual(other.note, 'replied STOP')

    def test_withdrawn_items_cannot_be_acted_on(self):
        OutreachItem.objects.filter(pk=self.item.pk).update(status=Status.WITHDRAWN)
        for action in ('sent', 'stop', 'undo'):
            self.assertEqual(self.act(action).status_code, 409, action)

    def test_undo_before_the_vault_records_it_and_409_after(self):
        self.act('sent', note='typo')
        undone = self.act('undo')
        self.assertEqual(undone.status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual((self.item.status, self.item.sent_at, self.item.acted_by), (Status.OPEN, None, None))

        self.act('stop')
        self.assertEqual(self.act('undo').json()['status'], 'OPEN')

        self.act('sent')
        OutreachItem.objects.filter(pk=self.item.pk).update(acknowledged_at=timezone.now())
        refused = self.act('undo')
        self.assertEqual(refused.status_code, 409)
        self.assertEqual(refused.json()['detail'], 'Already recorded in the vault; tell Azizi.')
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, Status.SENT)

    def test_undoing_a_stop_after_a_send_goes_back_to_sent(self):
        self.act('sent')
        self.act('stop')
        self.assertEqual(self.act('undo').json()['status'], 'SENT')

    def test_patch_changes_only_the_note(self):
        url = reverse('outreach_item', args=[self.item.pk])
        response = self.client.patch(url, {'note': 'call back Friday', 'status': 'SENT', 'message': 'x'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual((self.item.note, self.item.status, self.item.message),
                         ('call back Friday', Status.OPEN, 'Hi there, a short test message.'))
        self.assertEqual(self.client.put(url, {'note': 'x'}, format='json').status_code, 405)

    def test_owner_me_resolves_through_the_setting_and_unknown_falls_back_to_everyone(self):
        make_item('lead:azizi', owner='AZIZI')
        make_item('lead:sent', owner='AZIZI', status=Status.SENT, sent_at=timezone.now())

        def keys(**params):
            data = self.client.get(reverse('outreach_items'), params).json()
            return {OutreachItem.objects.get(pk=row['id']).key for row in data['results']}

        self.assertEqual(keys(owner='me', status='OPEN'), {'lead:azizi'})
        self.assertEqual(keys(owner='NAQIIB'), {'lead:aaa'})
        self.client.force_authenticate(self.unknown_admin)
        self.assertEqual(keys(owner='me', status='OPEN'), {'lead:aaa', 'lead:azizi'})
        # The sync key and vault path never reach the page
        row = self.client.get(reverse('outreach_items')).json()['results'][0]
        self.assertNotIn('key', row)
        self.assertNotIn('note_path', row)

    def test_summary_counts_open_and_sent_today_per_owner(self):
        make_item('lead:b', owner='AZIZI')
        make_item('lead:c', owner='AZIZI', status=Status.SENT, sent_at=timezone.now())
        make_item('lead:d', owner='AZIZI', status=Status.SENT, sent_at=timezone.now() - timedelta(days=2))
        data = self.client.get(reverse('outreach_summary')).json()
        self.assertEqual(data['me'], 'AZIZI')
        self.assertEqual(data['open'], {'AZIZI': 1, 'AKIF': 0, 'NAQIIB': 1})
        self.assertEqual(data['sent_today'], {'AZIZI': 1, 'AKIF': 0, 'NAQIIB': 0})
        self.client.force_authenticate(self.unknown_admin)
        self.assertIsNone(self.client.get(reverse('outreach_summary')).json()['me'])


class WhatsAppLinkTests(APITestCase):
    def test_message_is_fully_encoded(self):
        message = 'Hi Encik Ali & team #1\nSelamat pagi, boleh saya tanya? 50% 🙂 é/ü'
        url = OutreachItem(phone='60123456789', message=message).wa_url
        prefix = 'https://wa.me/60123456789?text='
        self.assertTrue(url.startswith(prefix))
        encoded = url[len(prefix):]
        for raw in (' ', '&', '#', '\n', '?', '/', '🙂'):
            self.assertNotIn(raw, encoded)
        self.assertIn('%0A', encoded)
        self.assertEqual(unquote(encoded), message)

    def test_leading_zero_becomes_malaysian_code_and_formatting_is_dropped(self):
        self.assertTrue(OutreachItem(phone='012-345 6789', message='x').wa_url.startswith('https://wa.me/60123456789?'))
        self.assertTrue(OutreachItem(phone='+60 11-2345 6789', message='x').wa_url.startswith('https://wa.me/601123456789?'))

    def test_no_phone_uses_the_link(self):
        self.assertEqual(OutreachItem(phone='', link='https://example.test/contact', message='x').wa_url,
                         'https://example.test/contact')


class PostgresLockingTests(APITestCase):
    """Tests run on SQLite, which ignores row locks; compile the lock as PostgreSQL would see it."""

    def test_the_lock_covers_only_outreach_rows(self):
        from django.db.backends.postgresql.base import DatabaseWrapper

        postgres = DatabaseWrapper({
            'NAME': 'x', 'USER': '', 'PASSWORD': '', 'HOST': '', 'PORT': '', 'OPTIONS': {}, 'TIME_ZONE': None,
            'CONN_MAX_AGE': 0, 'CONN_HEALTH_CHECKS': False, 'AUTOCOMMIT': True, 'ATOMIC_REQUESTS': False, 'TEST': {},
        }, alias='postgres-sql-only')
        postgres.get_autocommit = lambda: False
        for queryset in (locked_items().filter(pk=1), locked_items().filter(key__in=['a', 'b'])):
            sql = queryset.query.get_compiler(connection=postgres).as_sql()[0]
            self.assertNotIn('JOIN', sql)
            self.assertTrue(sql.endswith('FOR UPDATE OF "outreach_outreachitem"'), sql[-80:])
