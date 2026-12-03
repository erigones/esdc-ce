from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.sms.smsapi.views',

    path('callback/', 'callback', name='sms_smsapi_callback'),
)
