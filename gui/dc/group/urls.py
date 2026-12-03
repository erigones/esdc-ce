from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'gui.dc.group.views',

    path('', 'dc_group_list', name='dc_group_list'),
    path('form/', 'dc_group_form', name='dc_group_form'),
    path('form/admin/', 'admin_group_form', name='admin_group_form'),
)
