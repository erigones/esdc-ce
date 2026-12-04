from core.urlcompat import path, re_path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.network.views',

    # base
    # /network - get
    path('', 'net_list', name='api_net_list'),

    # ip
    # /network/ip/<subnet> - get
    path('ip/', 'subnet_ip_list', name='api_ip_list'),
    re_path(r'^ip/(?P<subnet>[0-9\./]+)/$', 'subnet_ip_list', name='api_subnet_ip_list'),

    # base
    # /network/<name> - get, create, set, delete
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/$', 'net_manage', name='api_net_manage'),

    # ip
    # /network/<name>/ip - get
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/ip/$', 'net_ip_list', name='api_net_ip_list'),
    # /network/<name>/ip/<ip> - get, create, delete
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/ip/(?P<ip>[0-9\.]+)/$', 'net_ip', name='api_net_ip'),

    # vm
    # /network/<name>/vm - get
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/vm/$', 'net_vm_list', name='api_net_vm_list'),
)
