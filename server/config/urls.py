from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path

admin.site.site_header = "DIET:CHECK 검수 관리"
admin.site.site_title = "DIET:CHECK"
admin.site.index_title = "검수 이력과 근거 데이터"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/login/", LoginView.as_view(template_name="login.html")),
    path("accounts/logout/", LogoutView.as_view()),
    path("api/v1/", include("reviews.urls")),
]
