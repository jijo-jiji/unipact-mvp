"""Push notifications to the phone app: device registration and the Firebase sender (Firebase itself is mocked)."""
import json
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from unipact_backend import push
from users.models import DeviceToken, User

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
ACCOUNT = json.dumps({'project_id': 'unipact-test', 'client_email': 'push@unipact-test.iam.gserviceaccount.com',
                      'private_key': KEY, 'token_uri': 'https://oauth2.googleapis.com/token'})


def response(status_code=200, body=None, text=''):
    r = mock.Mock(status_code=status_code, text=text or json.dumps(body or {}))
    r.json.return_value = body or {}
    r.raise_for_status = mock.Mock()
    return r


class DeviceTokenTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='a@x.my', email='a@x.my', password='Blue-Kettle-Run-88')
        self.client.force_authenticate(self.user)

    def test_register_move_and_remove(self):
        url = reverse('device_tokens')
        self.assertEqual(self.client.post(url, {'token': 'abc', 'platform': 'ios'}).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post(url, {'token': 'abc', 'platform': 'ios'}).status_code, status.HTTP_200_OK)
        self.assertEqual(DeviceToken.objects.count(), 1)
        self.assertEqual(self.client.post(url, {'token': 'abc', 'platform': 'windows'}).status_code, 400)
        # Someone else signs in on the same phone: the token moves to them
        other = User.objects.create_user(username='b@x.my', email='b@x.my', password='Blue-Kettle-Run-88')
        self.client.force_authenticate(other)
        self.client.post(url, {'token': 'abc', 'platform': 'ios'})
        self.assertEqual(DeviceToken.objects.get().user, other)
        self.assertEqual(self.client.delete(url, {'token': 'abc'}).status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(DeviceToken.objects.exists())


class SenderTests(APITestCase):
    def setUp(self):
        push._token_cache.update(value=None, expires=0)
        self.user = User.objects.create_user(username='a@x.my', email='a@x.my', password='Blue-Kettle-Run-88')
        DeviceToken.objects.create(user=self.user, token='live', token_hash=push.token_hash('live'), platform='android')
        DeviceToken.objects.create(user=self.user, token='gone', token_hash=push.token_hash('gone'), platform='ios')

    def test_off_without_firebase_settings(self):
        with mock.patch('unipact_backend.push.requests.post') as post, self.captureOnCommitCallbacks(execute=True):
            push.notify([self.user], 'Hello', 'World', '/campus')
        post.assert_not_called()

    @override_settings(FCM_SERVICE_ACCOUNT_JSON=ACCOUNT)
    def test_sends_to_each_phone_and_forgets_dead_ones(self):
        def fake_post(url, **kwargs):
            if 'oauth2' in url:
                return response(body={'access_token': 'ya29.test', 'expires_in': 3600})
            if kwargs['json']['message']['token'] == 'gone':
                return response(404, text='{"error": {"status": "NOT_FOUND", "details": [{"errorCode": "UNREGISTERED"}]}}')
            return response(body={'name': 'projects/unipact-test/messages/1'})

        with mock.patch('unipact_backend.push.requests.post', side_effect=fake_post) as post, \
                self.captureOnCommitCallbacks(execute=True):
            push.notify([self.user], 'Waiting for your signature', 'MIIT Berselawat 2.0', '/campus/approvals?open=1')
        sends = [c for c in post.call_args_list if 'fcm.googleapis.com' in c.args[0]]
        self.assertEqual(len(sends), 2)
        message = sends[0].kwargs['json']['message']
        self.assertEqual(message['notification']['title'], 'Waiting for your signature')
        self.assertEqual(message['data']['path'], '/campus/approvals?open=1')
        self.assertEqual(sends[0].kwargs['headers']['Authorization'], 'Bearer ya29.test')
        self.assertEqual(list(DeviceToken.objects.values_list('token', flat=True)), ['live'])

    @override_settings(FCM_SERVICE_ACCOUNT_JSON=ACCOUNT)
    def test_a_firebase_outage_never_breaks_the_action(self):
        with mock.patch('unipact_backend.push.requests.post', side_effect=ConnectionError('down')), \
                self.captureOnCommitCallbacks(execute=True):
            push.notify([self.user], 'Hello', 'World')  # no exception
