from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'gui.dc.storage.views',

    path('', 'dc_storage_list', name='dc_storage_list'),
    path('form/', 'dc_storage_form', name='dc_storage_form'),
)
