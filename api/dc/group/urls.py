from core.urlcompat import path, re_path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.dc.group.views',

    # /group - get
    path('', 'dc_group_list', name='api_dc_group_list'),
    # /group/<name> - get, post, delete
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/$', 'dc_group', name='api_dc_group'),
)
