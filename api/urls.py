from django.urls import include
from core.urlcompat import path
from core.urlcompat import patterns
from django.conf import settings

urlpatterns = patterns(
    'api.base.views',

    path('task/', include('api.task.urls')),
    path('accounts/', include('api.accounts.urls')),
    path('vm/', include('api.vm.urls')),
    path('node/', include('api.node.urls')),
    path('network/', include('api.network.urls')),
    path('image/', include('api.image.urls')),
    path('imagestore/', include('api.imagestore.urls')),
    path('template/', include('api.template.urls')),
    path('iso/', include('api.iso.urls')),
    path('dc/', include('api.dc.urls')),
    path('system/', include('api.system.urls')),
    path('ping/', 'api_ping', name='api_ping'),
)

if settings.SMS_ENABLED:
    urlpatterns += patterns('', path('sms/', include('api.sms.urls')))

if settings.MON_ZABBIX_ENABLED:
    urlpatterns += patterns('', path('mon/', include('api.mon.urls')))

if settings.DNS_ENABLED:
    urlpatterns += patterns('', path('dns/', include('api.dns.urls')))
