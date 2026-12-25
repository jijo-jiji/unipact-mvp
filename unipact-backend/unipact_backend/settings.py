"""
Django settings for unipact_backend project.

Everything environment-specific is read from environment variables (or a local .env file).
See .env.example for the full list. Local development works with no .env at all;
set DJANGO_ENV=production on the server to switch on the production safeguards.
"""

import os
import sys
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


def env_list(name, default=''):
    return [item.strip() for item in os.getenv(name, default).split(',') if item.strip()]


ENVIRONMENT = os.getenv('DJANGO_ENV', 'development').lower()
IS_PRODUCTION = ENVIRONMENT == 'production'
TESTING = 'test' in sys.argv


# ------------------------------------------------------------------
# Core security
# ------------------------------------------------------------------

DEBUG = env_bool('DJANGO_DEBUG', default=not IS_PRODUCTION)
if IS_PRODUCTION and DEBUG:
    raise ImproperlyConfigured('DJANGO_DEBUG must be false when DJANGO_ENV=production.')

SECRET_KEY = os.getenv('DJANGO_SECRET_KEY') or os.getenv('SECRET_KEY')
if not SECRET_KEY:
    if IS_PRODUCTION:
        raise ImproperlyConfigured('Set DJANGO_SECRET_KEY in production (at least 50 random characters).')
    # Development-only key: never used when DJANGO_ENV=production
    SECRET_KEY = 'django-insecure-dev-only-key-do-not-use-in-production'

ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', '' if IS_PRODUCTION else 'localhost,127.0.0.1,testserver')
if IS_PRODUCTION and not ALLOWED_HOSTS:
    raise ImproperlyConfigured('Set DJANGO_ALLOWED_HOSTS, e.g. "api.unipact.my".')
# Render sets this to the service's own *.onrender.com address (its health checks and pre-DNS testing use it)
RENDER_EXTERNAL_HOSTNAME = os.getenv('RENDER_EXTERNAL_HOSTNAME')
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)


# ------------------------------------------------------------------
# Applications
# ------------------------------------------------------------------

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Third Party
    'rest_framework',
    'corsheaders',
    'storages',

    # Local Apps
    'users',
    'campaigns',
    'payments',
    'impact',
    'outreach',
    'catalog',

    'rest_framework_simplejwt',
    'django_filters',
    'reviews',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # serves admin/static files in production
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'unipact_backend.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'unipact_backend.wsgi.application'


# ------------------------------------------------------------------
# Database: SQLite locally, PostgreSQL via DATABASE_URL in production
# ------------------------------------------------------------------

DATABASE_URL = os.getenv('DATABASE_URL')
if IS_PRODUCTION and not DATABASE_URL:
    raise ImproperlyConfigured('Set DATABASE_URL to your PostgreSQL connection string in production.')

# How long a server process keeps its database connection open. Keep it under the database's own idle
# shutdown (Neon suspends a quiet database after 5 minutes): a connection kept across that shutdown is dead,
# and reusing it stalled requests for about 18 seconds until it timed out. A new connection costs well under
# a second, so after a quiet minute we simply open a fresh one.
DATABASE_CONN_MAX_AGE = int(os.getenv('DATABASE_CONN_MAX_AGE', '60'))

DATABASES = {
    'default': dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=DATABASE_CONN_MAX_AGE,
        conn_health_checks=True,
        ssl_require=env_bool('DATABASE_SSL_REQUIRE', default=IS_PRODUCTION),
    ) if DATABASE_URL else {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}
if DATABASES['default']['ENGINE'] == 'django.db.backends.postgresql':
    # Give up on an unreachable database within seconds, instead of leaving the request hanging
    DATABASES['default'].setdefault('OPTIONS', {})['connect_timeout'] = int(os.getenv('DATABASE_CONNECT_TIMEOUT', '10'))


# ------------------------------------------------------------------
# Passwords
# ------------------------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# ------------------------------------------------------------------
# Internationalization
# ------------------------------------------------------------------

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True


# ------------------------------------------------------------------
# Static & uploaded files
# ------------------------------------------------------------------

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Uploaded files go to S3-compatible object storage (Cloudflare R2, AWS S3, DigitalOcean Spaces)
# when USE_S3=true. Required in production: server disks are wiped on redeploy on most hosts.
USE_S3 = env_bool('USE_S3', default=False)
if IS_PRODUCTION and not USE_S3 and not env_bool('ALLOW_LOCAL_MEDIA', default=False):
    raise ImproperlyConfigured('Set USE_S3=true and the AWS_* storage settings in production (or ALLOW_LOCAL_MEDIA=true for a VPS with a persistent disk).')

if USE_S3:
    AWS_ACCESS_KEY_ID = os.getenv('AWS_ACCESS_KEY_ID')
    AWS_SECRET_ACCESS_KEY = os.getenv('AWS_SECRET_ACCESS_KEY')
    AWS_STORAGE_BUCKET_NAME = os.getenv('AWS_STORAGE_BUCKET_NAME')
    AWS_S3_ENDPOINT_URL = os.getenv('AWS_S3_ENDPOINT_URL')  # e.g. https://<account>.r2.cloudflarestorage.com
    AWS_S3_REGION_NAME = os.getenv('AWS_S3_REGION_NAME', 'auto')
    AWS_S3_SIGNATURE_VERSION = 's3v4'
    AWS_S3_FILE_OVERWRITE = False
    AWS_DEFAULT_ACL = None
    # Student IDs, SSM documents and client footage are private: links are signed and expire
    AWS_QUERYSTRING_AUTH = True
    AWS_QUERYSTRING_EXPIRE = int(os.getenv('AWS_QUERYSTRING_EXPIRE', '3600'))
    missing = [name for name in ('AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_STORAGE_BUCKET_NAME') if not os.getenv(name)]
    if missing:
        raise ImproperlyConfigured(f'USE_S3 is on but these settings are missing: {", ".join(missing)}')
    DEFAULT_FILE_STORAGE_BACKEND = 'storages.backends.s3.S3Storage'
else:
    DEFAULT_FILE_STORAGE_BACKEND = 'django.core.files.storage.FileSystemStorage'

STORAGES = {
    'default': {'BACKEND': DEFAULT_FILE_STORAGE_BACKEND},
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage' if (DEBUG or TESTING)
        else 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

# Upload limits (MB), enforced in unipact_backend/validators.py
MAX_DOCUMENT_UPLOAD_MB = int(os.getenv('MAX_DOCUMENT_UPLOAD_MB', '10'))
MAX_PROJECT_FILE_UPLOAD_MB = int(os.getenv('MAX_PROJECT_FILE_UPLOAD_MB', '500'))
MAX_IMAGE_UPLOAD_MB = int(os.getenv('MAX_IMAGE_UPLOAD_MB', '5'))
# Projects from before the talent rate + percentage rule (catalog/site_settings.py: markup_percent) only.
# Default UniPact cut of a project's full fee (percent). Per-campaign overrides live on Campaign.platform_fee_percent.
DEFAULT_PLATFORM_FEE_PERCENT = os.getenv('DEFAULT_PLATFORM_FEE_PERCENT', '10')
# The card checkout is a simulation that marks payments as paid without collecting any money.
# Never allow it in production: clients pay by bank transfer and an admin records the payment.
MOCK_PAYMENTS_ENABLED = env_bool('MOCK_PAYMENTS_ENABLED', default=not IS_PRODUCTION)
if IS_PRODUCTION and MOCK_PAYMENTS_ENABLED:
    raise ImproperlyConfigured('MOCK_PAYMENTS_ENABLED must be false in production: the demo checkout collects no money.')

# Time limits from the agreements, in working days (Monday to Friday, Malaysian time)
ACCEPTANCE_WORKING_DAYS = int(os.getenv('ACCEPTANCE_WORKING_DAYS', '5'))  # client reviews a milestone, else it is accepted
PAYOUT_WORKING_DAYS = int(os.getenv('PAYOUT_WORKING_DAYS', '7'))  # UniPact pays the talent after acceptance

# Project conversations (campaigns/messaging.py): the longest message, and how long the conversation
# stays open for new messages after the project is completed (it stays readable after that)
PROJECT_MESSAGE_MAX_LENGTH = int(os.getenv('PROJECT_MESSAGE_MAX_LENGTH', '4000'))
# A file sent in a conversation (same file types as project files; bigger files belong in project files)
PROJECT_MESSAGE_MAX_ATTACHMENT_MB = int(os.getenv('PROJECT_MESSAGE_MAX_ATTACHMENT_MB', '25'))
PROJECT_CHAT_DAYS_AFTER_COMPLETION = int(os.getenv('PROJECT_CHAT_DAYS_AFTER_COMPLETION', '30'))
# The shortest gap between two "you have new messages" emails to the same person about the same project
PROJECT_MESSAGE_EMAIL_INTERVAL_MINUTES = int(os.getenv('PROJECT_MESSAGE_EMAIL_INTERVAL_MINUTES', '60'))

# Students are matched only once the client has accepted a quotation (off under the test runner, so tests
# that aren't about quotations needn't create one; the quotation tests switch it on)
QUOTATION_BEFORE_MATCHING = env_bool('QUOTATION_BEFORE_MATCHING', default=not TESTING)

# Whether students must have accepted the Talent Agreement before taking a job, and clients the Client
# Service Agreement before confirming a team or paying (users/agreements.py). Off under the test runner
# so unrelated tests don't each have to accept one; the agreement tests switch it on.
AGREEMENTS_ENFORCED = env_bool('AGREEMENTS_ENFORCED', default=not TESTING)

# ToyyibPay (FPX online banking). The sandbox (dev.toyyibpay.com) and live (toyyibpay.com) accounts each
# have their own key and category; keep both pairs in the host's environment settings and switch with
# TOYYIBPAY_MODE. It defaults to "sandbox" so nothing charges real money until you choose "live".
# Online payment is offered only when the active pair is set; otherwise clients pay by bank transfer.
TOYYIBPAY_MODE = os.getenv('TOYYIBPAY_MODE', 'sandbox').strip().lower()
if TOYYIBPAY_MODE not in ('sandbox', 'live'):
    raise ImproperlyConfigured('TOYYIBPAY_MODE must be "sandbox" or "live".')
TOYYIBPAY_SANDBOX_SECRET_KEY = os.getenv('TOYYIBPAY_SANDBOX_SECRET_KEY', '').strip()
TOYYIBPAY_SANDBOX_CATEGORY_CODE = os.getenv('TOYYIBPAY_SANDBOX_CATEGORY_CODE', '').strip()
# TOYYIBPAY_SECRET_KEY / TOYYIBPAY_CATEGORY_CODE are the original names and are treated as the live pair
TOYYIBPAY_LIVE_SECRET_KEY = (os.getenv('TOYYIBPAY_LIVE_SECRET_KEY') or os.getenv('TOYYIBPAY_SECRET_KEY', '')).strip()
TOYYIBPAY_LIVE_CATEGORY_CODE = (os.getenv('TOYYIBPAY_LIVE_CATEGORY_CODE') or os.getenv('TOYYIBPAY_CATEGORY_CODE', '')).strip()
# Sandbox payments are fake money, so in production only these accounts (emails, comma separated) may make them
TOYYIBPAY_SANDBOX_TESTERS = [email.lower() for email in env_list('TOYYIBPAY_SANDBOX_TESTERS')]
# Outreach page (WhatsApp messages prepared by the vault). The token lets the vault sync call the API;
# under 32 characters the sync endpoints stay switched off. OUTREACH_OWNERS maps each sender to the email
# they log in with: "AZIZI=a@x.com,AKIF=b@x.com,NAQIIB=c@x.com". Both are set on the host, never in the repo.
OUTREACH_SYNC_TOKEN = os.getenv('OUTREACH_SYNC_TOKEN', '').strip()
OUTREACH_OWNERS = {}
for _pair in env_list('OUTREACH_OWNERS'):
    _owner, _, _email = _pair.partition('=')
    if _owner.strip() and _email.strip():
        OUTREACH_OWNERS[_email.strip().lower()] = _owner.strip().upper()
# Corporate FPX (B2B) lets companies pay above the RM 30,000 personal FPX limit; the fee is charged to UniPact
TOYYIBPAY_ENABLE_FPX_B2B = env_bool('TOYYIBPAY_ENABLE_FPX_B2B', default=True)
TOYYIBPAY_BILL_EXPIRY_DAYS = int(os.getenv('TOYYIBPAY_BILL_EXPIRY_DAYS', '3'))
# Bank-transfer invoices. When all three bank settings are set, a client who pays by bank transfer is
# emailed a numbered PDF invoice straight away; without them, admins are asked to invoice by hand.
UNIPACT_BANK_NAME = os.getenv('UNIPACT_BANK_NAME', '').strip()
UNIPACT_BANK_ACCOUNT_NAME = os.getenv('UNIPACT_BANK_ACCOUNT_NAME', '').strip()
UNIPACT_BANK_ACCOUNT_NUMBER = os.getenv('UNIPACT_BANK_ACCOUNT_NUMBER', '').strip()
INVOICE_DUE_DAYS = int(os.getenv('INVOICE_DUE_DAYS', '7'))
# The business printed at the top of every invoice: as registered with SSM
INVOICE_ISSUER_NAME = os.getenv('INVOICE_ISSUER_NAME', 'UNIPACT DIGITAL SOLUTIONS')
INVOICE_ISSUER_REGISTRATION_NO = os.getenv('INVOICE_ISSUER_REGISTRATION_NO', '202603205508 (JR0194048-V)')
INVOICE_ISSUER_ADDRESS = os.getenv(
    'INVOICE_ISSUER_ADDRESS',
    'Unit 21-7, 16 Jalan Raja Ali, Off Jalan Raja Abdullah,\nKampung Baru, 50300 Kuala Lumpur',
)
# Printed beside the website at the top of every document; the email falls back to SUPPORT_EMAIL
UNIPACT_CONTACT_EMAIL = os.getenv('UNIPACT_CONTACT_EMAIL', '').strip()
UNIPACT_CONTACT_PHONE = os.getenv('UNIPACT_CONTACT_PHONE', '').strip()
# The first number the system gives out in a series, so it never repeats one already used on a document
# written by hand. UP-2026 quotations and invoices had reached 076 by hand in November 2026.
DOCUMENT_NUMBER_STARTS = {
    series.strip(): int(first) for series, _, first in
    (entry.partition('=') for entry in os.getenv('DOCUMENT_NUMBER_STARTS', 'UP-2026=101').split(',') if '=' in entry)
}

# This API's public address, for ToyyibPay's server-to-server payment callback (e.g. https://api.unipact.my)
API_PUBLIC_URL = os.getenv('API_PUBLIC_URL', '').rstrip('/')
# Keep large uploads on disk while processing instead of in memory
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024


DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'users.User'

# The Django admin lives at an unguessable path in production, e.g. DJANGO_ADMIN_URL=ops-7f3k2/
ADMIN_URL = os.getenv('DJANGO_ADMIN_URL', 'admin/')


# ------------------------------------------------------------------
# REST Framework & rate limiting
# ------------------------------------------------------------------

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'unipact_backend.authentication.CookieJWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': os.getenv('THROTTLE_ANON', '120/min'),
        'user': os.getenv('THROTTLE_USER', '600/min'),
        # Brute-force protection for credentials, applied per IP address
        'login': os.getenv('THROTTLE_LOGIN', '10/min'),
        'register': os.getenv('THROTTLE_REGISTER', '20/hour'),
        'token_refresh': os.getenv('THROTTLE_TOKEN_REFRESH', '60/min'),
        # Stops "forgot password" being used to spam someone's inbox
        'password_reset': os.getenv('THROTTLE_PASSWORD_RESET', '5/hour'),
        'password_change': os.getenv('THROTTLE_PASSWORD_CHANGE', '10/hour'),
        # Same reasoning for "resend my confirmation link"
        'email_verify': os.getenv('THROTTLE_EMAIL_VERIFY', '5/hour'),
        # Posting in a project's conversation, per account
        'project_message': os.getenv('THROTTLE_PROJECT_MESSAGE', '30/min'),
        # Workshop check-in and feedback forms, per IP (one room shares one Wi-Fi address)
        'workshop_checkin': os.getenv('THROTTLE_WORKSHOP_CHECKIN', '300/hour'),
        # The vault's outreach sync (machine calls with a shared token), per IP
        'outreach_sync': os.getenv('THROTTLE_OUTREACH_SYNC', '60/hour'),
    },
    # Don't leak the browsable API in production
    'DEFAULT_RENDERER_CLASSES': (
        ('rest_framework.renderers.JSONRenderer',) if IS_PRODUCTION
        else ('rest_framework.renderers.JSONRenderer', 'rest_framework.renderers.BrowsableAPIRenderer')
    ),
}

if TESTING:
    # Tests fire many requests from one "IP"; keep limits out of the way (throttle tests override these)
    REST_FRAMEWORK['DEFAULT_THROTTLE_CLASSES'] = ()
    REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'].update({
        'login': '10000/min', 'register': '10000/min', 'token_refresh': '10000/min',
        'password_reset': '10000/min', 'password_change': '10000/min', 'email_verify': '10000/min',
        'project_message': '10000/min', 'workshop_checkin': '10000/min', 'outreach_sync': '10000/min',
    })

# Throttle counters: set REDIS_URL when running more than one server process so limits are shared
REDIS_URL = os.getenv('REDIS_URL')
CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': REDIS_URL}
    if REDIS_URL else {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}
}

# Number of reverse proxies in front of Django (Render/Railway/Nginx = 1), so throttling sees the real client IP
NUM_PROXIES = int(os.getenv('NUM_PROXIES', '1' if IS_PRODUCTION else '0'))
REST_FRAMEWORK['NUM_PROXIES'] = NUM_PROXIES or None


# ------------------------------------------------------------------
# CORS / CSRF: which frontend origins may call the API with cookies
# ------------------------------------------------------------------

CORS_ALLOW_CREDENTIALS = True
CORS_ALLOWED_ORIGINS = env_list(
    'CORS_ALLOWED_ORIGINS',
    '' if IS_PRODUCTION else 'http://localhost:5173,http://127.0.0.1:5173',
)
CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS', ','.join(CORS_ALLOWED_ORIGINS))
if IS_PRODUCTION and not CORS_ALLOWED_ORIGINS:
    raise ImproperlyConfigured('Set CORS_ALLOWED_ORIGINS to your frontend URL, e.g. "https://unipact.my".')


# ------------------------------------------------------------------
# Auth cookies (JWT)
# ------------------------------------------------------------------

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': False,  # token_blacklist app is not installed
    'AUTH_HEADER_TYPES': ('Bearer',),
}

# Host the frontend and API on the same site (e.g. unipact.my + api.unipact.my) so "Lax" works.
# Only use "None" if they are on unrelated domains; that also requires HTTPS.
AUTH_COOKIE_SECURE = env_bool('AUTH_COOKIE_SECURE', default=IS_PRODUCTION)
AUTH_COOKIE_SAMESITE = os.getenv('AUTH_COOKIE_SAMESITE', 'Lax')
AUTH_COOKIE_DOMAIN = os.getenv('AUTH_COOKIE_DOMAIN') or None  # e.g. ".unipact.my"
if AUTH_COOKIE_SAMESITE == 'None' and not AUTH_COOKIE_SECURE:
    raise ImproperlyConfigured('AUTH_COOKIE_SAMESITE=None requires AUTH_COOKIE_SECURE=true.')


# ------------------------------------------------------------------
# Website address (used for links in emails) & transactional email
# ------------------------------------------------------------------

FRONTEND_URL = os.getenv('FRONTEND_URL', '' if IS_PRODUCTION else 'http://localhost:5173').rstrip('/')
if IS_PRODUCTION and not FRONTEND_URL:
    raise ImproperlyConfigured('Set FRONTEND_URL to the public website address, e.g. "https://unipact.my" (used in email links).')

# Any SMTP provider works: Resend, Brevo, SendGrid, Mailgun, Amazon SES, Zoho, Google Workspace.
# Without EMAIL_HOST, emails are printed to the console instead of being sent (handy locally).
EMAIL_HOST = os.getenv('EMAIL_HOST', '')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_SSL = env_bool('EMAIL_USE_SSL', default=False)
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', default=not EMAIL_USE_SSL)
EMAIL_TIMEOUT = int(os.getenv('EMAIL_TIMEOUT', '10'))
EMAIL_BACKEND = os.getenv('EMAIL_BACKEND') or (
    'django.core.mail.backends.smtp.EmailBackend' if EMAIL_HOST else 'django.core.mail.backends.console.EmailBackend'
)
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'UniPact <no-reply@unipact.local>')
SERVER_EMAIL = DEFAULT_FROM_EMAIL
SUPPORT_EMAIL = os.getenv('SUPPORT_EMAIL', '')  # shown in emails and used as the reply-to address

if IS_PRODUCTION and not EMAIL_HOST and not env_bool('ALLOW_CONSOLE_EMAIL', default=False):
    raise ImproperlyConfigured('Set EMAIL_HOST and the EMAIL_* settings in production so password resets and notifications are delivered.')

# Password reset links expire after an hour (Django's default is 3 days)
PASSWORD_RESET_TIMEOUT = int(os.getenv('PASSWORD_RESET_TIMEOUT', '3600'))
# Club committee invitation links stop working after this many days (the club can resend)
CLUB_INVITE_TTL_DAYS = int(os.getenv('CLUB_INVITE_TTL_DAYS', '14'))
# Seconds an "confirm your email" link stays valid (default 3 days)
EMAIL_VERIFY_TIMEOUT = int(os.getenv('EMAIL_VERIFY_TIMEOUT', str(3 * 24 * 3600)))
# Seconds the "set your password" link in an account an admin created stays valid (default 7 days).
# "Forgot password?" sends a fresh one, so an expired link doesn't need an admin.
ACCOUNT_INVITE_TIMEOUT = int(os.getenv('ACCOUNT_INVITE_TIMEOUT', str(7 * 24 * 3600)))


# ------------------------------------------------------------------
# HTTPS & browser security headers (production)
# ------------------------------------------------------------------

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
X_FRAME_OPTIONS = 'DENY'

if IS_PRODUCTION:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', default=True)
    SECURE_HSTS_SECONDS = int(os.getenv('SECURE_HSTS_SECONDS', '31536000'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', default=True)
    SECURE_HSTS_PRELOAD = env_bool('SECURE_HSTS_PRELOAD', default=False)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    if not SECURE_HSTS_PRELOAD:
        # Preloading hard-codes HTTPS-only into browsers and is very hard to undo: opt in deliberately
        SILENCED_SYSTEM_CHECKS = ['security.W021']
    # Health checks from the hosting platform come in over plain HTTP internally
    SECURE_REDIRECT_EXEMPT = [r'^api/health/$']


# ------------------------------------------------------------------
# Error monitoring (Sentry): off unless SENTRY_DSN is set
# ------------------------------------------------------------------

SENTRY_DSN = os.getenv('SENTRY_DSN', '')
if SENTRY_DSN and not TESTING:
    import sentry_sdk

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=os.getenv('SENTRY_ENVIRONMENT', ENVIRONMENT),
        release=os.getenv('SENTRY_RELEASE') or None,
        # Fraction of requests traced for performance monitoring (0 = errors only)
        traces_sample_rate=float(os.getenv('SENTRY_TRACES_SAMPLE_RATE', '0')),
        # Never send passwords, cookies, emails or IP addresses to Sentry (PDPA)
        send_default_pii=False,
    )


# ------------------------------------------------------------------
# Logging: errors to stdout so the hosting platform captures them
# ------------------------------------------------------------------

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': os.getenv('LOG_LEVEL', 'INFO' if IS_PRODUCTION else 'WARNING')},
}
