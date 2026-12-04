from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'gui.dc.template.views',

    path('', 'dc_template_list', name='dc_template_list'),
    path('form/', 'dc_template_form', name='dc_template_form'),
)
