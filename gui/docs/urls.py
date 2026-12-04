from core.urlcompat import path
from core.urlcompat import patterns

urlpatterns = patterns(
    'gui.docs.views',

    path('faq/', 'faq', name='faq'),
    path('api/', 'api', name='api_docs'),
    path('user-guide/', 'user_guide', name='user_guide'),
)
