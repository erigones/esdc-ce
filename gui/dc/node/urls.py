from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'gui.dc.node.views',

    path('', 'dc_node_list', name='dc_node_list'),
    path('form/', 'dc_node_form', name='dc_node_form'),
)
