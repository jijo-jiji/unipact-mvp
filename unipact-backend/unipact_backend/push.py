"""Push notifications to the UniPact phone app, through Firebase Cloud Messaging (FCM HTTP v1), which delivers to
both Android and iPhone (with the Apple push key uploaded to the Firebase project).

Off until FCM_SERVICE_ACCOUNT_JSON is set (the Firebase service account key, as JSON or base64-encoded JSON):
until then `notify()` does nothing, and the matching email still goes out as before.

Pushes are sent after the database transaction commits, like emails, and a failure never breaks the action
that caused it. Tokens FCM reports as dead (app uninstalled, signed out) are removed.
"""
import base64
import hashlib
import json
import logging
import threading
import time

import requests
from django.conf import settings
from django.db import transaction

logger = logging.getLogger(__name__)
SCOPE = 'https://www.googleapis.com/auth/firebase.messaging'
_token_cache = {'value': None, 'expires': 0}
_lock = threading.Lock()


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def service_account():
    raw = (getattr(settings, 'FCM_SERVICE_ACCOUNT_JSON', '') or '').strip()
    if not raw:
        return None
    if not raw.startswith('{'):
        raw = base64.b64decode(raw).decode()
    return json.loads(raw)


def enabled():
    try:
        return service_account() is not None
    except (ValueError, json.JSONDecodeError):
        logger.error('FCM_SERVICE_ACCOUNT_JSON is not valid JSON; push notifications are off.')
        return False


def _access_token(account):
    """A short-lived OAuth token for FCM, from the service account key (signed JWT grant)."""
    import jwt  # PyJWT, installed with djangorestframework-simplejwt; RS256 needs `cryptography`

    with _lock:
        if _token_cache['value'] and _token_cache['expires'] > time.time() + 60:
            return _token_cache['value']
        now = int(time.time())
        assertion = jwt.encode({'iss': account['client_email'], 'scope': SCOPE, 'aud': account['token_uri'],
                                'iat': now, 'exp': now + 3600}, account['private_key'], algorithm='RS256')
        response = requests.post(account['token_uri'], data={
            'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer', 'assertion': assertion}, timeout=10)
        response.raise_for_status()
        data = response.json()
        _token_cache.update(value=data['access_token'], expires=time.time() + int(data.get('expires_in', 3600)))
        return _token_cache['value']


def _message(token, title, body, path):
    return {'message': {
        'token': token,
        'notification': {'title': title[:200], 'body': body[:1000]},
        'data': {'path': path or '/'},
        'android': {'priority': 'high', 'notification': {'color': '#0B1E63'}},
        'apns': {'payload': {'aps': {'sound': 'default'}}},
    }}


def _deliver(user_ids, title, body, path):
    from users.models import DeviceToken

    try:
        account = service_account()
        devices = list(DeviceToken.objects.filter(user_id__in=user_ids, user__is_active=True))
        if not account or not devices:
            return
        url = f'https://fcm.googleapis.com/v1/projects/{account["project_id"]}/messages:send'
        headers = {'Authorization': f'Bearer {_access_token(account)}'}
        for device in devices:
            response = requests.post(url, json=_message(device.token, title, body, path), headers=headers, timeout=10)
            dead = ((response.status_code == 404 and 'UNREGISTERED' in response.text)
                    or (response.status_code == 400 and 'registration token is not a valid' in response.text))
            if dead:
                device.delete()  # the app was uninstalled or the token expired
            elif response.status_code >= 400:
                logger.warning('Push to %s failed: %s %s', device.pk, response.status_code, response.text[:300])
    except Exception:  # noqa: BLE001 - a push problem must never break the user's action
        logger.exception('Push notification "%s" failed', title)


def notify(users, title, body, path='/'):
    """Push to every phone these people are signed in on, once the current transaction commits."""
    user_ids = sorted({u.pk for u in users if u is not None})
    if not user_ids or not enabled():
        return
    transaction.on_commit(lambda: _deliver(user_ids, title, body, path))
