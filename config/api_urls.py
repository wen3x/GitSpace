from django.http import JsonResponse
from django.urls import path


def api_root(request):
    return JsonResponse(
        {
            "message": "Welcome to GitSpace API",
            "version": "v1",
        }
    )


urlpatterns = [
    path("", api_root, name="api-root"),
]
