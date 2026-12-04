# -*- coding: utf-8 -*-
"""Compatibility helpers for Django APIs removed after 1.8."""

# Django 4 removed the public constant, but this is still the session key used
# by django.utils.translation.set_language() and by the GUI language switcher.
LANGUAGE_SESSION_KEY = '_language'
