from django.urls import include
from core.urlcompat import path, re_path
from core.urlcompat import patterns
from django.contrib import admin
from django.conf import settings

handler403 = 'core.views.forbidden'
handler404 = 'core.views.page_not_found'
handler500 = 'core.views.server_error'

urlpatterns = patterns(
    'core.views',

    # api urls - WARNING: Do NOT change this URL
    path('api/', include('api.urls')),
    # gui urls
    path('', include('gui.urls')),
    # Socket.IO is handled by sio.server.WSGIApp before Django sees the
    # request (see core/wsgi.py); no legacy URL route is needed here.
)

if settings.THIRD_PARTY_APPS_ENABLED:
    # Allow to overload ESDC CE URLs with third party app custom functionality.
    for app in settings.THIRD_PARTY_APPS:
        urlpatterns = patterns('', path('', include(app + '.urls')),) + urlpatterns

if settings.DEBUG:
    urlpatterns = patterns(
        '',

        re_path(r'^media/(?P<path>.*)$', 'django.views.static.serve', {'document_root': settings.MEDIA_ROOT,
                                                                       'show_indexes': True}),
        path('', include('django.contrib.staticfiles.urls')),
        # Django Admin URLs
        re_path(r'^' + settings.ADMIN_URL, include(admin.site.urls)),
    ) + urlpatterns
