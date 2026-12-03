from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'gui.dc.iso.views',

    path('', 'dc_iso_list', name='dc_iso_list'),
    path('form/', 'dc_iso_form', name='dc_iso_form'),
    path('form/admin/', 'admin_iso_form', name='admin_iso_form'),
)
