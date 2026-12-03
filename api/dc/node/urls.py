from core.urlcompat import path, re_path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.dc.node.views',

    # /node - get
    path('', 'dc_node_list', name='api_dc_node_list'),
    # /node/<hostname> - get, create, set, delete
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/$', 'dc_node', name='api_dc_node'),
)
