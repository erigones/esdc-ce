from core.urlcompat import path, re_path
from core.urlcompat import patterns

urlpatterns = patterns(
    'api.imagestore.views',

    # base
    # /imagestore - get, set
    path('', 'imagestore_list',
         name='api_imagestore_list'),
    # /imagestore/<name> - get, set
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/$', 'imagestore_manage',
            name='api_imagestore_manage'),

    # image
    # /imagestore/<name>/image - get
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/image/$', 'imagestore_image_list',
            name='api_imagestore_list'),
    # /imagestore/<name>/image/<uuid> - get, create
    re_path(r'^(?P<name>[A-Za-z0-9\._-]+)/image/(?P<uuid>[a-z0-9-]+)/$', 'imagestore_image_manage',
            name='api_imagestore_image_manage'),
)
