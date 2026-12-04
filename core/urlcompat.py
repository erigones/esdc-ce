# -*- coding: utf-8 -*-
"""
Compatibility helpers for the legacy Django 1.8 URLconfs used by esdc-ce.

Django 1.8 allowed URL patterns to be declared with ``patterns(prefix, ...)``
and string view names resolved relative to ``prefix``.  Those APIs were
removed long ago.  Keeping this tiny adapter lets the existing URL modules
stay readable while running on Django 5.2.

New code should use ``django.urls.re_path`` directly.
"""

from django.urls import path as _django_path, re_path as _django_re_path
from django.urls.resolvers import RegexPattern, URLPattern
from django.utils.module_loading import import_string


class _LegacyURL:
    __slots__ = ('regex', 'view', 'kwargs', 'name', 'is_path')

    def __init__(self, regex, view, kwargs=None, name=None, is_path=False):
        self.regex = regex
        self.view = view
        self.kwargs = kwargs
        self.name = name
        self.is_path = is_path


def path(route, view, kwargs=None, name=None):
    """Declare a path(), delaying string view names until patterns() runs."""
    if isinstance(view, str):
        return _LegacyURL(route, view, kwargs, name, is_path=True)
    return _django_path(route, view, kwargs, name)


def re_path(regex, view, kwargs=None, name=None):
    """Declare a re_path(), delaying string view names until patterns() runs."""
    if isinstance(view, str):
        return _LegacyURL(regex, view, kwargs, name, is_path=False)
    return _django_re_path(regex, view, kwargs, name)


def url(regex, view, kwargs=None, name=None):
    """Declare a URL pattern, allowing a string view name for later resolution."""
    return _LegacyURL(regex, view, kwargs, name, is_path=False)


def _resolve_view(prefix, view):
    if isinstance(view, str):
        if prefix:
            view = '%s.%s' % (prefix, view)
        view = import_string(view)
    return view


def patterns(prefix, *urls):
    """Resolve a legacy ``patterns()`` block into Django 5 URL patterns.

    ``django-upgrade`` converted most ``url()`` calls to ``path()``/``re_path()``
    but kept the legacy string view names.  Resolve those names here using the
    block prefix, so the URL modules do not need to be rewritten by hand.
    """
    resolved = []

    for item in urls:
        if isinstance(item, _LegacyURL):
            view = _resolve_view(prefix, item.view)
            if item.is_path:
                resolved.append(_django_path(item.regex, view, item.kwargs, item.name))
            else:
                resolved.append(_django_re_path(item.regex, view, item.kwargs, item.name))
            continue

        if isinstance(item, URLPattern) and isinstance(item.callback, str):
            callback = _resolve_view(prefix, item.callback)
            pattern = item.pattern

            if isinstance(pattern, RegexPattern):
                resolved.append(_django_re_path(pattern.regex.pattern, callback, item.default_args, item.name))
            else:
                resolved.append(_django_path(pattern._route, callback, item.default_args, item.name))
            continue

        resolved.append(item)

    return resolved
