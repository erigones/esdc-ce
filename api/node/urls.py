from django.urls import include
from core.urlcompat import path, re_path
from core.urlcompat import patterns
from django.conf import settings

urlpatterns = patterns(
    'api.node.views',

    # storage
    # /node/<hostname>/storage - get
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/storage/$', 'node_storage_list', name='api_node_storage_list'),
    # /node/<hostname>/storage/<zpool> - get, create, set, delete
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/storage/(?P<zpool>[A-Za-z0-9\._-]+)/$', 'node_storage',
            name='api_node_storage'),

    # image
    # /node/<hostname>/storage/<zpool>/image - get
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/storage/(?P<zpool>[A-Za-z0-9\._-]+)/image/$',
            'node_image_list', name='api_node_image_list'),
    # /node/<hostname>/storage/<zpool>/image/<name> - get, create, delete
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/storage/(?P<zpool>[A-Za-z0-9\._-]+)/image/(?P<name>[A-Za-z0-9\._-]+)/$',
            'node_image', name='api_node_image'),

    # define
    # /node/define - get
    path('define/', 'node_define_list', name='api_node_define_list'),
    # /node/<hostname>/define - get, set, delete
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/define/$', 'node_define', name='api_node_define'),

    # snapshot
    # /node/<hostname>/snapshot/<zpool> - get, set
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/storage/(?P<zpool>[A-Za-z0-9\._-]+)/snapshot/$',
            'node_vm_snapshot_list', name='api_node_vm_snapshot_list'),

    # backup
    # /node/<hostname>/backup - get
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/backup/$', 'node_vm_backup_list', name='api_node_vm_backup_list'),

    # define backup
    # /node/<hostname>/define/backup - get
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/define/backup/$',
            'node_vm_define_backup_list', name='api_node_vm_define_backup_list'),

    # vm
    # /node/<hostname>/vm-harvest - create (dc aware)
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/vm-harvest/$', 'harvest_vm', name='api_harvest_vm'),
    # /node/<hostname>/vm - get (dc unaware)
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/vm/$', 'node_vm_list', name='api_vm_list'),

    # base
    # /node - get
    path('', 'node_list', name='api_node_list'),
    # /node/<hostname> - get
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/$', 'node_manage', name='api_node_manage'),

    # sysinfo
    # /node/<hostname>/sysinfo - put
    re_path(r'^(?P<hostname>[A-Za-z0-9\._-]+)/sysinfo/$', 'node_sysinfo', name='api_node_sysinfo')
)

if settings.MON_ZABBIX_ENABLED:
    urlpatterns += patterns('', path('', include('api.mon.node.urls')))
