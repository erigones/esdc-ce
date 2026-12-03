from core.urlcompat import path, re_path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.iso.views',

    # base
    # /iso - get
    path('', 'iso_list', name='api_iso_list'),
    # /iso/<name> - get, create, set, delete
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/$', 'iso_manage', name='api_iso_manage'),
)
