from django.urls import path

from . import views

urlpatterns = [
    path("health", views.Health.as_view()),
    path("meta", views.Meta.as_view()),
    path("samples", views.Samples.as_view()),
    path("products/identify", views.Identify.as_view()),
    path("photos", views.Photos.as_view()),
    path("reviews", views.Reviews.as_view()),
    path("reviews/<uuid:review_id>", views.ReviewDetail.as_view()),
    path("reviews/<uuid:review_id>/product", views.ConfirmProduct.as_view()),
    path("reviews/<uuid:review_id>/runs", views.Runs.as_view()),
    path("claims/<int:claim_id>/decisions", views.Decisions.as_view()),
]
