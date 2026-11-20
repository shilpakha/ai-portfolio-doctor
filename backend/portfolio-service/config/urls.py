from django.contrib import admin
from django.urls import path
from portfolios.views import health_check

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check),
]