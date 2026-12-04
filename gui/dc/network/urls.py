from core.urlcompat import path, re_path
from core.urlcompat import patterns

urlpatterns = patterns(
    'gui.dc.network.views',

    path('', 'dc_network_list', name='dc_network_list'),
    path('form/dc/', 'dc_network_form', name='dc_network_form'),
    path('form/admin/', 'admin_network_form', name='admin_network_form'),
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/ip/$', 'dc_network_ip_list', name='dc_network_ip_list'),
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/ip/form/$', 'network_ip_form', name='network_ip_form'),
    re_path(r'^(?P<network>[0-9\.]+)/(?P<netmask>[0-9]+)/(?P<vlan_id>[0-9]+)/ip/$', 'dc_subnet_ip_list',
            name='dc_subnet_ip_list'),
)
