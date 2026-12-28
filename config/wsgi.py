"""
WSGI config for config project.

It exposes the WSGI callable as a module-level variable named ``application``.
"""

import logging
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_wsgi_application()

# Arbitrary stable 64-bit key for coordinating startup migrations across Gunicorn workers.
_MIGRATION_LOCK_KEY = 88442211001122


def _run_startup_migrations_with_lock():
    """Block until acquiring PostgreSQL advisory lock, then apply pending migrations once."""
    from django.core.management import call_command
    from django.db import connection

    logger = logging.getLogger('django.request')
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_advisory_lock(%s)', [_MIGRATION_LOCK_KEY])

    try:
        call_command('migrate', '--noinput', verbosity=0)
    except Exception:
        logger.exception('Startup migration failed while holding advisory lock.')
        raise
    finally:
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_unlock(%s)', [_MIGRATION_LOCK_KEY])


if os.environ.get('APP_ENV', '').strip().lower() == 'production':
    _run_startup_migrations_with_lock()
