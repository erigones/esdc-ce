"""
Socket.IO transport for the Danube Cloud GUI.

The legacy gevent-socketio implementation cannot run on Python 3.12 with
gevent 24.  This module keeps the browser-facing event protocol used by
``sio/static/sio/js/esio.js`` but serves it through python-socketio instead.

The WSGI application in :mod:`core.wsgi` routes ``/socket.io/`` requests here
before handing everything else to Django.
"""

import json
import logging
import threading
import time

import socketio
from django.contrib.auth.middleware import AuthenticationMiddleware
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.handlers.wsgi import WSGIRequest

from api.utils import encoders

from sio.monitor import que_monitor
from sio.namespaces import APINamespace
from que.erigonesd import cq
from vms.middleware import DcMiddleware

logger = logging.getLogger(__name__)

# Same-origin only: the browser loads the GUI and Socket.IO from the same
# scheme, host and port, including when the GUI is reached over the LAN.
sio = socketio.Server(
    async_mode='threading',
    cors_allowed_origins=[],
    ping_interval=25,
    ping_timeout=60,
    logger=False,
    engineio_logger=False,
)

SESSIONS = {}
_monitor_lock = threading.Lock()
_monitor_started = False


def build_django_request(environ):
    """Build an authenticated Django request from an Engine.IO WSGI environ."""
    request = WSGIRequest(environ.copy())

    # Run the same session and authentication middleware used by the GUI.
    # DcMiddleware expects an authenticated user and attaches request.dc and
    # request.dc_user_permissions, which the API views rely on.
    for middleware in (SessionMiddleware, AuthenticationMiddleware, DcMiddleware):
        middleware(lambda _request: None).process_request(request)

    return request


def _json_safe(data):
    """Convert a payload to plain JSON types.

    API responses carry sets, datetimes, UUIDs and Decimal values, which the
    plain ``json`` encoder used by python-socketio refuses; the event would be
    dropped with a TypeError inside the packet encoder.  The conversion uses
    the same encoder as the REST responses, so both transports carry the same
    shapes to the browser.
    """
    return json.loads(json.dumps(data, cls=encoders.JSONEncoder))


def _emit_to(sid, event, args):
    """Emit a Socket.IO event, preserving multiple callback arguments.

    python-socketio passes a list as one payload argument.  The client-side
    listener in esio.js expands that list again, so events keep the same
    argument order as the legacy implementation.
    """
    if not args:
        data = None
    elif len(args) == 1:
        data = args[0]
    else:
        data = args
    sio.emit(event, _json_safe(data), to=sid)


def _get_session(sid):
    session = SESSIONS.get(sid)
    if session is None:
        logger.debug('Ignoring Socket.IO event for unknown session %s', sid)
    return session


def _ensure_monitor():
    """Start the shared Celery event monitor once, on first subscription."""
    global _monitor_started

    with _monitor_lock:
        if _monitor_started:
            return
        _monitor_started = True

    def monitor_loop():
        while True:
            try:
                que_monitor(cq, _info=logger.info, _debug=logger.debug)
            except Exception:
                logger.exception('Socket.IO que event monitor terminated; retrying in 5 seconds')
                time.sleep(5)
            else:
                logger.warning('Socket.IO que event monitor exited; restarting in 5 seconds')
                time.sleep(5)

    threading.Thread(target=monitor_loop, daemon=True, name='sio-que-monitor').start()


def _disconnect_session(session):
    logger.debug('Socket.IO session %s closed', session.sess_id)


@sio.event
def connect(sid, environ, auth=None):
    """Accept only requests carrying a valid, logged-in Django session."""
    try:
        request = build_django_request(environ)
    except Exception:
        logger.exception('Could not build Django request for Socket.IO session %s', sid)
        return False

    if not request.user.is_authenticated:
        logger.warning('Rejecting unauthenticated Socket.IO session %s from %s',
                       sid, environ.get('REMOTE_ADDR'))
        return False

    try:
        session = APINamespace(
            request=request,
            sess_id=sid,
            emit_callback=lambda event, args: _emit_to(sid, event, args),
            disconnect_callback=_disconnect_session,
        )
    except Exception:
        logger.exception('Could not initialize Socket.IO session %s for user %s',
                         sid, request.user.username)
        return False

    SESSIONS[sid] = session
    logger.info('Socket.IO session %s connected for user %s from %s',
                sid, request.user.username, environ.get('REMOTE_ADDR'))
    return True


@sio.event
def disconnect(sid):
    session = SESSIONS.pop(sid, None)
    if session is not None:
        session.disconnect()


@sio.on('subscribe')
def on_subscribe(sid, *args):
    session = _get_session(sid)
    if session is not None:
        session.on_subscribe(*args)
        _ensure_monitor()


@sio.on('unsubscribe')
def on_unsubscribe(sid, *args):
    session = _get_session(sid)
    if session is not None:
        session.on_unsubscribe(*args)


@sio.on('user_vms_tags')
def on_user_vms_tags(sid, user_vms_tags=None):
    session = _get_session(sid)
    if session is not None:
        session.on_user_vms_tags(user_vms_tags)


@sio.on('dc_switch')
def on_dc_switch(sid, *args):
    session = _get_session(sid)
    if session is not None:
        session.on_dc_switch(*args)


def _api_event_handler(module):
    def handler(sid, method, view, args=None, kwargs=None):
        session = _get_session(sid)
        if session is not None:
            getattr(session, 'on_' + module)(method, view, args or [], kwargs or {})

    return handler


for _module in ('task', 'vm', 'mon', 'node'):
    sio.on(_module, _api_event_handler(_module))
