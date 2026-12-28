"""
Django settings for config project.
"""

from pathlib import Path
import os
from urllib.parse import urlparse, unquote


# =========================================================
# BASE DIRECTORY
# =========================================================

BASE_DIR = Path(__file__).resolve().parent.parent


# =========================================================
# SECURITY
# =========================================================

APP_ENV = os.environ.get('APP_ENV', 'development').strip().lower()
if APP_ENV not in {'development', 'test', 'production'}:
    raise RuntimeError('APP_ENV must be development, test, or production.')

_secret_key = os.environ.get('DJANGO_SECRET_KEY', '').strip()
if APP_ENV == 'production' and not _secret_key:
    raise RuntimeError('DJANGO_SECRET_KEY is required when APP_ENV=production.')
SECRET_KEY = _secret_key or 'local-development-only-change-before-deploy'

_debug_value = os.environ.get('DJANGO_DEBUG', 'true' if APP_ENV == 'development' else 'false').strip().lower()
if _debug_value not in {'1', '0', 'true', 'false', 'yes', 'no'}:
    raise RuntimeError('DJANGO_DEBUG must be a boolean value (true/false).')
DEBUG = _debug_value in {'1', 'true', 'yes'}

ALLOWED_HOSTS = [host.strip() for host in os.environ.get('DJANGO_ALLOWED_HOSTS', '').split(',') if host.strip()]
if APP_ENV == 'production' and not ALLOWED_HOSTS:
    raise RuntimeError('DJANGO_ALLOWED_HOSTS must contain at least one host when APP_ENV=production.')
if APP_ENV == 'production' and DEBUG:
    raise RuntimeError('DJANGO_DEBUG must be false when APP_ENV=production.')


# =========================================================
# APPLICATIONS
# =========================================================

INSTALLED_APPS = [

    # Django built-in apps
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Our project apps
    'apps.accounts',
    'apps.tenants.apps.TenantsConfig',
    'apps.products',
    'apps.accessories',
    'apps.sales',
    'apps.customers',
    'apps.suppliers',
    'apps.repairs',
    'apps.invoices',
    'apps.returns',
    'apps.expenses',
    'apps.reports',
    'apps.dashboard',
    'apps.settings_app',
    'apps.backup',
    'apps.notifications',
    'apps.ai_assistant',
    'apps.import_export',
    'apps.finance',
    'apps.accounting.apps.AccountingConfig',
]


# =========================================================
# MIDDLEWARE
# =========================================================

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',

    'django.contrib.sessions.middleware.SessionMiddleware',

    'django.middleware.common.CommonMiddleware',

    'django.middleware.csrf.CsrfViewMiddleware',

    'django.contrib.auth.middleware.AuthenticationMiddleware',

    'apps.tenants.middleware.ActiveShopMiddleware',
    'apps.accounts.middleware.ForcePasswordChangeMiddleware',

    'django.contrib.messages.middleware.MessageMiddleware',

    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]


# =========================================================
# URL CONFIGURATION
# =========================================================

ROOT_URLCONF = 'config.urls'
LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'dashboard:home'
LOGOUT_REDIRECT_URL = 'accounts:login'


# =========================================================
# TEMPLATES
# =========================================================

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',

        'DIRS': [
            BASE_DIR / 'templates',
        ],

        'APP_DIRS': True,

        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',

                'django.contrib.auth.context_processors.auth',

                'django.contrib.messages.context_processors.messages',
                'apps.tenants.context_processors.active_shop_context',
            ],
        },
    },
]


# =========================================================
# WSGI
# =========================================================

WSGI_APPLICATION = 'config.wsgi.application'


# =========================================================
# PRODUCTION HTTPS / COOKIES / CSRF / HSTS
# =========================================================

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]

if APP_ENV == 'production':
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = os.environ.get('DJANGO_SECURE_SSL_REDIRECT', 'true').strip().lower() in {'1', 'true', 'yes'}
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_SECURE_HSTS_SECONDS', '31536000'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False


# =========================================================
# DATABASE
# =========================================================

_LOCAL_DB_HOSTS = {'localhost', '127.0.0.1', '::1'}

DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()
if DATABASE_URL:
    _parsed_db = urlparse(DATABASE_URL)
    if _parsed_db.scheme not in {'postgres', 'postgresql'}:
        raise RuntimeError('This project requires PostgreSQL; DATABASE_URL must use postgres:// or postgresql://.')
    _db_host = (_parsed_db.hostname or '').strip().lower()
    if APP_ENV == 'production' and (not _db_host or _db_host in _LOCAL_DB_HOSTS):
        raise RuntimeError('Production requires an external PostgreSQL host in DATABASE_URL (localhost/127.0.0.1 is not allowed).')
    _database = {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': unquote(_parsed_db.path.lstrip('/')),
        'USER': unquote(_parsed_db.username or ''),
        'PASSWORD': unquote(_parsed_db.password or ''),
        'HOST': _parsed_db.hostname or '127.0.0.1',
        'PORT': str(_parsed_db.port or 5432),
        'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '60')),
        'OPTIONS': {'connect_timeout': int(os.environ.get('DB_CONNECT_TIMEOUT', '5'))},
    }
else:
    DB_ENGINE = os.environ.get('DB_ENGINE', 'postgresql').strip().lower()
    if DB_ENGINE != 'postgresql':
        raise RuntimeError('This project requires PostgreSQL; set DB_ENGINE=postgresql.')

    if APP_ENV == 'production':
        _explicit_db_name = os.environ.get('DB_NAME', '').strip()
        _explicit_db_user = os.environ.get('DB_USER', '').strip()
        _explicit_db_host = os.environ.get('DB_HOST', '').strip()
        if not (_explicit_db_name and _explicit_db_user and _explicit_db_host):
            raise RuntimeError('Production requires DATABASE_URL or explicit DB_NAME, DB_USER, and DB_HOST environment variables.')
        if _explicit_db_host.lower() in _LOCAL_DB_HOSTS:
            raise RuntimeError('Production requires an external PostgreSQL DB_HOST (localhost/127.0.0.1 is not allowed).')
        if _explicit_db_name == 'alfakhama_saas':
            raise RuntimeError('Production cannot use the local alfakhama_saas database name.')

    try:
        db_port = int(os.environ.get('DB_PORT', '5432'))
        if not 1 <= db_port <= 65535:
            raise ValueError
    except ValueError as exc:
        raise RuntimeError('DB_PORT must be an integer between 1 and 65535.') from exc

    _database = {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME', 'alfakhama_saas'),
        'USER': os.environ.get('DB_USER', 'alfakhama_app'),
        'HOST': os.environ.get('DB_HOST', '127.0.0.1'),
        'PORT': str(db_port),
        'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '60')),
        'OPTIONS': {'connect_timeout': int(os.environ.get('DB_CONNECT_TIMEOUT', '5'))},
    }

    # When DB_PASSWORD is absent, libpq can use its external pgpass.conf file.
    # Never store a database password in project settings or .env.example.
    _database_password = os.environ.get('DB_PASSWORD')
    if _database_password:
        _database['PASSWORD'] = _database_password

DATABASES = {'default': _database}


# =========================================================
# PASSWORD VALIDATION
# =========================================================

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'UserAttributeSimilarityValidator'
        ),
    },

    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'MinimumLengthValidator'
        ),
    },

    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'CommonPasswordValidator'
        ),
    },

    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'NumericPasswordValidator'
        ),
    },
]


# =========================================================
# LANGUAGE & TIME
# =========================================================

LANGUAGE_CODE = 'ar'

TIME_ZONE = 'Asia/Aden'

USE_I18N = True

USE_TZ = True


# =========================================================
# STATIC FILES
# =========================================================

STATIC_URL = 'static/'

STATIC_ROOT = BASE_DIR / 'staticfiles'

STATICFILES_DIRS = [
    BASE_DIR / 'static',
]

WHITENOISE_USE_FINDERS = True


# =========================================================
# MEDIA FILES
# =========================================================

MEDIA_URL = 'media/'

MEDIA_ROOT = BASE_DIR / 'media'


# =========================================================
# AUTHENTICATION BACKENDS (Username or Email)
# =========================================================

AUTHENTICATION_BACKENDS = [
    'apps.accounts.backends.UsernameOrEmailBackend',
    'django.contrib.auth.backends.ModelBackend',
]


# =========================================================
# EMAIL (SMTP from environment variables — no hardcoded secrets)
# =========================================================

EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND',
    'django.core.mail.backends.smtp.EmailBackend'
    if APP_ENV == 'production'
    else 'django.core.mail.backends.console.EmailBackend',
)
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'true').strip().lower() in {'1', 'true', 'yes'}
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'Web Design <alfkhamhm10@gmail.com>')


# =========================================================
# DEFAULT PRIMARY KEY
# =========================================================

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# =========================================================
# LOGGING (ensure production errors print to container stderr)
# =========================================================

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
        },
    },
    'loggers': {
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}
