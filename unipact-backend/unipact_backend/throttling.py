from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle


class ScopedIPThrottle(SimpleRateThrottle):
    """
    Per-IP limit for sensitive, unauthenticated endpoints (login, registration, token refresh).
    Rates come from REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'][scope] and are read at request time,
    so they can be tuned with environment variables or overridden in tests.
    """

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope)

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': self.get_ident(request)}


class LoginThrottle(ScopedIPThrottle):
    scope = 'login'


class RegisterThrottle(ScopedIPThrottle):
    scope = 'register'


class TokenRefreshThrottle(ScopedIPThrottle):
    scope = 'token_refresh'


class PasswordResetThrottle(ScopedIPThrottle):
    scope = 'password_reset'


class PasswordChangeThrottle(ScopedIPThrottle):
    scope = 'password_change'


class EmailVerifyThrottle(ScopedIPThrottle):
    scope = 'email_verify'


class ProjectMessageThrottle(ScopedIPThrottle):
    """How fast one signed-in person may post project messages (per account, not per IP)."""
    scope = 'project_message'

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return self.cache_format % {'scope': self.scope, 'ident': request.user.pk}


class WorkshopCheckinThrottle(ScopedIPThrottle):
    # A whole room checks in from the same campus Wi-Fi within minutes, so this is generous
    scope = 'workshop_checkin'


class OutreachSyncThrottle(ScopedIPThrottle):
    # The vault sync runs every 15 minutes and makes three calls, so this leaves plenty of room
    scope = 'outreach_sync'
