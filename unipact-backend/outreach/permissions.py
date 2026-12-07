import hmac

from django.conf import settings
from rest_framework import authentication, exceptions, permissions

from users.models import User

SYNC_TOKEN_MIN_LENGTH = 32


class IsAdminRole(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == User.Role.ADMIN)


class SyncDisabled(exceptions.APIException):
    status_code = 503
    default_detail = 'Outreach sync is not configured.'


class HasSyncToken(permissions.BasePermission):
    """The vault's sync script: `Authorization: Bearer <OUTREACH_SYNC_TOKEN>`. Off unless a long token is set."""

    def has_permission(self, request, view):
        expected = settings.OUTREACH_SYNC_TOKEN
        if len(expected) < SYNC_TOKEN_MIN_LENGTH:
            raise SyncDisabled()
        scheme, _, given = request.META.get('HTTP_AUTHORIZATION', '').partition(' ')
        if scheme != 'Bearer' or not given or not hmac.compare_digest(given.strip().encode(), expected.encode()):
            raise exceptions.NotAuthenticated('Missing or wrong sync token.')
        return True


class SyncTokenHeader(authentication.BaseAuthentication):
    """Signs nobody in (HasSyncToken does the check); it only makes a refused sync call answer 401, not 403.
    Using it instead of the cookie login also means CSRF does not apply."""

    def authenticate(self, request):
        return None

    def authenticate_header(self, request):
        return 'Bearer'
