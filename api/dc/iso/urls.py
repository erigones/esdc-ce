from core.urlcompat import path, re_path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.dc.iso.views',

    # /iso - get
    path('', 'dc_iso_list', name='api_dc_iso_list'),
    # /iso/<name> - get, create, delete
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/$', 'dc_iso', name='api_dc_iso'),
)
