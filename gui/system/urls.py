from core.urlcompat import path
from core.urlcompat import patterns
from django.views.generic import RedirectView

urlpatterns = patterns(
    'gui.system.views',

    path('', RedirectView.as_view(url='/system/overview/', permanent=False)),
    path('overview/', 'overview', name='system_overview'),
    path('settings/', 'settings', name='system_settings'),
    path('maintenance/', 'maintenance', name='system_maintenance'),
    path('maintenance/update/form/', 'system_update_form', name='system_update_form'),
    path('maintenance/node-update/form/', 'system_node_update_form', name='system_node_update_form'),
)
