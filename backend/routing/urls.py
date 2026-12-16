from django.urls import path

from .views import GeocodeView, HealthCheckView, PlanRouteView

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health"),
    path("geocode/", GeocodeView.as_view(), name="geocode"),
    path("plan-route/", PlanRouteView.as_view(), name="plan-route"),
]
