from core.urlcompat import re_path
from core.urlcompat import patterns

# noinspection PyPep8
urlpatterns = patterns(
    'gui.vm.replication.views',
    re_path(r'^vm/(?P<hostname>[A-Za-z0-9\._-]+)/replication/$', 'replication_form', name='vm_replication_form'),
)
