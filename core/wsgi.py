"""
WSGI config for ESDC project.

This module contains the WSGI application used by Django's development server
and any production WSGI deployments. It should expose a module-level variable
named ``application``. Django's ``runserver`` and ``runfcgi`` commands discover
this application via the ``WSGI_APPLICATION`` setting.

Usually you will have the standard Django WSGI application here, but it also
might make sense to replace the whole Django WSGI application with a custom one
that later delegates to the Django one. For example, you could introduce WSGI
middleware here, or combine a Django application with an application of another
framework.

"""
import os

from django.conf import settings
from django.core.wsgi import get_wsgi_application
import socketio
from whitenoise import WhiteNoise

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")

# Gunicorn serves the application only; WhiteNoise makes the collected static
# files available from the same loopback origin as the GUI.  Socket.IO 4 is
# handled by the WSGI wrapper before a request reaches Django.
django_application = WhiteNoise(
    get_wsgi_application(),
    root=settings.STATIC_ROOT,
    prefix=settings.STATIC_URL,
)

# Import after get_wsgi_application() so the Django app registry is ready for
# the models imported by the Socket.IO session bridge.
from sio.server import sio  # noqa: E402

application = socketio.WSGIApp(sio, django_application)
