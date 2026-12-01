"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from rest_framework_simplejwt.views import TokenRefreshView

from accounts.views import DonorRegistrationView, SignInView
from donors.appointment_views import (
    CoordinatorAppointmentCancelView,
    CoordinatorAppointmentListView,
    CoordinatorAppointmentRecordView,
    CoordinatorAppointmentStartView,
)
from inventory import views as inventory_views


# Sign-in returns a JWT (US-02, US-06); /api/health/ is a quick uptime check.
def health(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api-auth/", include("rest_framework.urls")),  # login for the browsable API
    path("api/donors/", include("donors.urls")),
    path("api/appointments/", CoordinatorAppointmentListView.as_view(), name="appointments"),
    path(
        "api/appointments/<int:appointment_id>/start/",
        CoordinatorAppointmentStartView.as_view(), name="appointment-start",
    ),
    path(
        "api/appointments/<int:appointment_id>/record/",
        CoordinatorAppointmentRecordView.as_view(), name="appointment-record",
    ),
    path(
        "api/appointments/<int:appointment_id>/cancel/",
        CoordinatorAppointmentCancelView.as_view(), name="appointment-cancel",
    ),
    # Authentication & Access
    path("api/auth/register/", DonorRegistrationView.as_view(), name="register"),
    path("api/auth/token/", SignInView.as_view(), name="token"),
    path("api/auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    # Inventory Management (US-07)
    path("api/units/", inventory_views.BloodUnitListCreate.as_view(), name="units"),
    # US-12
    path(
        "api/inventory/dashboard/",
        inventory_views.InventoryDashboardView.as_view(),
        name="inventory-dashboard",
    ),
    path(
        "api/inventory/thresholds/",
        inventory_views.StockThresholdView.as_view(),
        name="stock-thresholds",
    ),
    path("api/units/<int:unit_id>/", inventory_views.BloodUnitDetail.as_view(), name="unit-detail"),
    # US-17
    path(
        "api/units/<int:unit_id>/discard/",
        inventory_views.BloodUnitDiscard.as_view(),
        name="unit-discard",
    ),
    # Blood Request Management
    path("api/requests/", include("request.urls")),
    path("api/forecast/", include("forecasting.urls")),
]
