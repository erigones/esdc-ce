from core.urlcompat import path, re_path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.dc.storage.views',

    # /storage - get
    path('', 'dc_storage_list', name='api_dc_storage_list'),
    # /storage/<zpool_node> - get, create, delete
    re_path(r'^(?P<zpool_node>[A-Za-z0-9\._-]+@[A-Za-z0-9\._-]+)/$', 'dc_storage', name='api_dc_storage'),
)
