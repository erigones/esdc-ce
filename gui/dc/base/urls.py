from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'gui.dc.base.views',

    path('form/', 'dc_settings_form', name='dc_settings_form'),
    path('table/', 'dc_settings_table', name='dc_settings_table'),
    path('', 'dc_settings', name='dc_settings'),
)
