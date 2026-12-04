from django.urls import include
from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.sms.views',

    path('smsapi/', include('api.sms.smsapi.urls')),
)
