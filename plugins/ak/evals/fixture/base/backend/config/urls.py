from django.urls import include, path

urlpatterns = [
    path("api/v1/a99/receiving/", include("receiving.urls")),
]
