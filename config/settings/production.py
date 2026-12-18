"""Production settings. Refuses to load with unsafe values."""

from config.settings.base import *  # noqa: F403
from config.settings.base import ALLOWED_HOSTS, DATABASES, DEBUG
from config.settings.guards import assert_production_safe

assert_production_safe(debug=DEBUG, allowed_hosts=ALLOWED_HOSTS, databases=DATABASES)

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
GUEST_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
