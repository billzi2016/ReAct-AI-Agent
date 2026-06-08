from django.urls import path
from web.api import api
from web import views

urlpatterns = [
    path("", views.index, name="index"),
    path("api/", api.urls),
]
