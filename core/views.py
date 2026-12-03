from django.views import defaults
from django.http import HttpResponseNotFound, HttpResponseServerError, HttpResponseForbidden


def forbidden(request, exception=None):
    """
    Custom 403 handler.
    """
    if request.path.startswith('/api/'):
        return HttpResponseForbidden('You do not have permission to access this resource',
                                     content_type='application/json')
    return defaults.permission_denied(request, exception)


def page_not_found(request, exception=None):
    """
    Custom 404 handler.
    """
    if request.path.startswith('/api/'):
        return HttpResponseNotFound('Resource not found', content_type='application/json')
    return defaults.page_not_found(request, exception)


def server_error(request):
    """
    Custom 500 error handler.
    """
    if request.path.startswith('/api/'):
        return HttpResponseServerError('Server Error', content_type='application/json')
    return defaults.server_error(request)
