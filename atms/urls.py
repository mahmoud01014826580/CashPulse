from django.urls import path
from . import views

urlpatterns = [
    path("", views.map_view, name="map"),

    path(
        "add-atm/",
        views.add_atm,
        name="add_atm",
    ),

    path(
        "api/atms/",
        views.ATMListCreateAPIView.as_view(),
        name="atm-list-create",
    ),

    path(
        "api/atms/<int:pk>/verify/",
        views.ATMVerificationAPIView.as_view(),
        name="atm-verify",
    ),

    path(
        "api/atms/<int:pk>/",
        views.ATMDetailAPIView.as_view(),
        name="atm-detail",
    ),

    path(
        "api/banks/",
        views.BankListCreateAPIView.as_view(),
        name="bank-list-create",
    ),

    path(
        "api/submissions/",
        views.ATMSubmissionListCreateAPIView.as_view(),
        name="atm-submission-list-create",
    ),

    
    path(
        "api/atms/<int:pk>/reports/",
        views.ATMReportCreateAPIView.as_view(),
        name="atm-report-create",
    ),

    
    path(
        "api/atms/<int:pk>/feedback/",
        views.ATMCustomerFeedbackCreateAPIView.as_view(),
        name="atm-customer-feedback-create",
    ),


    path(
        "api/atms/<int:pk>/admin-verify/",
        views.ATMAdminVerificationAPIView.as_view(),
        name="atm-admin-verify",
    ),


    path(
        "atm-import/",
        views.upload_atm_import,
        name="atm-import-upload",
    ),


    path(
        "atm-import/<int:batch_id>/review/",
        views.review_atm_import,
        name="atm-import-review",
    ),


    path(
        "atm-import/<int:batch_id>/approve/",
        views.approve_atm_import,
        name="atm-import-approve",
    ),


    path(
        "api/atms/<int:pk>/visit/",
        views.ATMVisitCreateAPIView.as_view(),
        name="atm-visit-create",
    ),


    path(
        "api/visits/pending-feedback/",
        views.ATMVisitPendingFeedbackAPIView.as_view(),
        name="pending-visit-feedback",
    ),


    path(
        "api/feedback/latest/",
        views.ATMLatestFeedbackAPIView.as_view(),
        name="atm-latest-feedback",
    ),


]


