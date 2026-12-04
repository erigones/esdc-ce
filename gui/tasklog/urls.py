from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'gui.tasklog.views',

    path('', 'index', name='tasklog'),
    path('last/', 'cached', name='tasklog_cached'),
)
