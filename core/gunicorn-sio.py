"""Gunicorn configuration for the Socket.IO application server.

The legacy ``gevent-socketio`` worker cannot run with python-socketio 5 and
gevent 24.  Socket.IO is served by ``socketio.WSGIApp`` in :mod:`core.wsgi`,
so this service only needs a threaded WSGI worker; Engine.IO sessions are
kept in process memory and must not be spread across multiple workers.
"""
import os

from core.settings import PROJECT_DIR
from core.utils import setup_server_software

setup_server_software()

proc_name = 'gunicorn-sio'
umask = 0o022
django_settings = 'core.settings'
bind = '127.0.0.1:8000'
workers = 1  # Socket.IO sessions live in process memory
worker_class = 'gthread'
threads = 100
debug = False
daemon = False
loglevel = 'info'
accesslog = os.path.join(PROJECT_DIR, 'var', 'log', 'gunicorn-sio.access_log')
errorlog = os.path.join(PROJECT_DIR, 'var', 'log', 'gunicorn-sio.error_log')
access_log_format = '"%(h)s %({X-FORWARDED-FOR}i)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s"'
x_forwarded_for_header = 'X-FORWARDED-FOR'
forwarded_allow_ips = '127.0.0.1'
graceful_timeout = 10
