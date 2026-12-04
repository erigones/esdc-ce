from django.urls import include
from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.mon.views',

    path('vm/', include('api.mon.vm.urls')),
    path('node/', include('api.mon.node.urls')),
    path('alert/', include('api.mon.alerting.urls')),
    path('action/', include('api.mon.alerting.action.urls')),
    path('', include('api.mon.base.urls')),
)
