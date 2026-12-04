from core.urlcompat import re_path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.mon.alerting.views',

    # /mon/alert - get
    re_path(r'^', 'mon_alert_list', name='api_mon_alert_list')
)
