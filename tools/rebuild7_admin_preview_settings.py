"""Only the exact disposable loopback admin preview; never production settings."""
import os
from rebuild7_admin_preview import validate_runtime, private_read

validate_runtime(os.environ)
# This placeholder is public and is never the active signing secret.
os.environ['ESTAKADA_DJANGO_SECRET'] = 'admin-preview-import-placeholder-only'
from config.settings.local_restore import *  # noqa: E402,F403

SECRET_KEY = private_read('django-secret').decode('ascii')
DATABASES['default']['OPTIONS']['options'] = '-c search_path=app,pg_catalog -c default_transaction_read_only=off'
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SERVICE_REQUESTS_ENABLED = False
