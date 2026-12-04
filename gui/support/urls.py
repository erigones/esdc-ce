from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'gui.support.views',

    path('add_ticket/', 'add_ticket', name='add_ticket'),
    path('add_ticket/submit/', 'add_ticket_submit', name='add_ticket_submit'),
)
