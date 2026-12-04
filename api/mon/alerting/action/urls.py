from core.urlcompat import path, re_path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.mon.alerting.action.views',

    # base
    # /action - get
    path('', 'mon_action_list', name='api_mon_action_list'),

    # /action/<action_name> - get, create, set, delete
    re_path(r'^(?P<action_name>[A-Za-z0-9._-]+)/$', 'mon_action_manage', name='api_mon_action_manage'),
)
