"""
WSGI config for config project.

It exposes the WSGI callable as a module-level variable named ``application``.
"""

import logging
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_wsgi_application()

if os.environ.get('APP_ENV', '').strip().lower() == 'production':
    try:
        from django.core.management import call_command
        call_command('migrate', '--noinput', verbosity=0)
    except Exception:
        logging.getLogger('django.request').exception('Auto-migrate on WSGI startup failed.')
