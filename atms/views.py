import json
from datetime import timedelta
from django.urls import reverse
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages
from django.core.exceptions import ValidationError
from .forms import ATMImportUploadForm
from .permissions import IsAdminOrReadOnly
from .services.osm_import import create_import_records
from atms.services.osm_import import approve_import_records
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.db import transaction
from django.shortcuts import redirect , get_object_or_404 , render
from django.utils import timezone
from rest_framework import generics , status
from rest_framework.response import Response
from rest_framework.permissions import (
    IsAdminUser,
    IsAuthenticated,
    IsAuthenticatedOrReadOnly,
)

from .models import (
    ATM,
    Bank ,
    ATMVisit,
    ATMReport,
    ATMSubmission,
    ATMImportBatch,
    ATMImportRecord,
    ATMCustomerFeedback,
)

from .serializers import (
    ATMSerializer,
    BankSerializer,
    ATMVisitSerializer,
    ATMReportSerializer,
    ATMSubmissionSerializer,
    ATMCustomerFeedbackSerializer
)




def map_view(request):
    governorate = request.session.get("governorate")

    print("SELECTED GOVERNORATE:", governorate)

    atms = ATM.objects.select_related("bank").all()

    print("MAP VIEW ATM COUNT:", atms.count())

    for atm in atms[:5]:
        print(
            "ATM:",
            atm.id,
            "LAT:",
            atm.latitude,
            "LNG:",
            atm.longitude,
            "GOV:",
            atm.governorate,
        )

    return render(
        request,
        "atms/map.html",
        {
            "atms": atms,
            "governorate": governorate,
        },
    )


class ATMListCreateAPIView(generics.ListCreateAPIView):

    queryset = ATM.objects.select_related("bank").all()

    serializer_class = ATMSerializer

    permission_classes = [IsAuthenticatedOrReadOnly]


    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class ATMDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    queryset = ATM.objects.select_related("bank").all()
    serializer_class = ATMSerializer
    permission_classes = [IsAdminOrReadOnly]

class ATMVerificationAPIView(generics.GenericAPIView):
    serializer_class = ATMSerializer

    queryset = ATM.objects.select_related(
        "bank",
        "created_by",
    ).all()

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        atm = self.get_object()

        try:
            verification_count = atm.add_verification(
                request.user
            )

        except ValueError as e:
            return JsonResponse(
                {
                    "success": False,
                    "error": str(e),
                },
                status=400,
            )

        return JsonResponse(
            {
                "success": True,
                "atm_id": atm.id,
                "verification_count": verification_count,
                "verification_status": atm.verification_status,
                "verified_at": atm.verified_at,
            },
            status=200,
        )



class ATMAdminVerificationAPIView(generics.GenericAPIView):

    queryset = ATM.objects.select_related(
        "bank",
        "created_by",
    ).all()

    permission_classes = [IsAdminUser]

    def post(self, request, pk):

        atm = self.get_object()

        try:
            atm.verify(user=request.user)

        except ValueError as e:
            return JsonResponse(
                {
                    "success": False,
                    "error": str(e),
                },
                status=400,
            )

        return JsonResponse(
            {
                "success": True,
                "atm_id": atm.id,
                "verification_status": atm.verification_status,
                "verified_at": atm.verified_at,
                "verified_by": request.user.username,
            },
            status=200,
        )



class ATMReportCreateAPIView(generics.CreateAPIView):
    serializer_class = ATMReportSerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        atm = get_object_or_404(
            ATM,
            pk=self.kwargs["pk"],
        )
        serializer.save(
            atm=atm,
            reported_by=self.request.user,
        )




class ATMCustomerFeedbackCreateAPIView(generics.CreateAPIView):

    serializer_class = ATMCustomerFeedbackSerializer
    permission_classes = [IsAuthenticated]

    def create(self, request, *args, **kwargs):

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        feedback_data = serializer.validated_data.copy()
        visit = feedback_data.pop("visit")

        with transaction.atomic():

            atm = get_object_or_404(
                ATM.objects.select_for_update(),
                pk=self.kwargs["pk"],
            )

            visit = get_object_or_404(
                ATMVisit.objects.select_for_update(),
                pk=visit.pk,
            )

            # Verify visit ownership
            if visit.user_id != request.user.id:
                return Response(
                    {
                        "success": False,
                        "error": "This visit does not belong to you.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Verify visit belongs to the requested ATM
            if visit.atm_id != atm.id:
                return Response(
                    {
                        "success": False,
                        "error": "This visit belongs to another ATM.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Prevent duplicate feedback
            if visit.status == "completed":
                return Response(
                    {
                        "success": False,
                        "error": "Feedback has already been submitted.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Feedback is available only after 10 minutes
            if visit.feedback_due_at > timezone.now():
                return Response(
                    {
                        "success": False,
                        "error": "Feedback is not available yet.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Prevent ATM owners from reporting their own ATM
            if atm.created_by_id == request.user.id:
                return Response(
                    {
                        "success": False,
                        "error": "You cannot report your own ATM.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Create a new feedback for this visit
            feedback = ATMCustomerFeedback.objects.create(
                atm=atm,
                visit=visit,
                reported_by=request.user,
                **feedback_data,
            )

            # Complete the visit
            visit.status = "completed"
            visit.completed_at = timezone.now()
            visit.save(
                update_fields=["status", "completed_at"]
            )

            # Count distinct users who reported this ATM as not found
            not_found_count = (
                ATMCustomerFeedback.objects.filter(
                    atm=atm,
                    location_status="not_found",
                    reported_by__isnull=False,
                )
                .values("reported_by_id")
                .distinct()
                .count()
            )

            # Handle two not-found reports
            if not_found_count >= 2:

                if atm.verification_status != "needs_review":

                    atm.mark_needs_review(
                        change_source="community_reports"
                    )

            # Return feedback response
            output_serializer = self.get_serializer(feedback)

            return Response(
                {
                    "success": True,
                    "created": True,
                    "not_found_count": not_found_count,
                    "feedback": output_serializer.data,
                    "verification_status": atm.verification_status,
                },
                status=status.HTTP_201_CREATED,
            )




class ATMVisitCreateAPIView(generics.GenericAPIView):

    serializer_class = ATMVisitSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):

        atm = get_object_or_404(
            ATM,
            pk=pk,
        )

        visit = ATMVisit.objects.create(
            atm=atm,
            user=request.user,
            feedback_due_at=(
                timezone.now() + timedelta(minutes=10)
            ),
        )

        serializer = self.get_serializer(visit)

        return Response(
            {
                "success": True,
                "message": "ATM visit registered successfully.",
                "visit": serializer.data,
            },
            status=status.HTTP_201_CREATED,
        )


class ATMVisitPendingFeedbackAPIView(generics.ListAPIView):

    serializer_class = ATMVisitSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        return ATMVisit.objects.filter(
            user=self.request.user,
            status="pending",
            feedback_due_at__lte=timezone.now(),
        ).select_related(
            "atm",
            "atm__bank",
        ).order_by("feedback_due_at")



class BankListCreateAPIView(generics.ListCreateAPIView):
    queryset = Bank.objects.all()
    serializer_class = BankSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]


class ATMSubmissionListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = ATMSubmissionSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated()]

        return [IsAuthenticated()]

    def get_queryset(self):
        return ATMSubmission.objects.select_related(
            "bank",
            "submitted_by",
            "reviewed_by",
        ).filter(
            submitted_by=self.request.user
        )

    def perform_create(self, serializer):
        serializer.save(
            submitted_by=self.request.user,
            status="pending",
        )


@staff_member_required
def upload_atm_import(request):

    if request.method == "POST":

        form = ATMImportUploadForm(request.POST, request.FILES)

        if form.is_valid():

            batch = ATMImportBatch.objects.create(
                area_name=form.cleaned_data["area_name"],
                governorate=form.cleaned_data["governorate"],
                uploaded_file=form.cleaned_data["uploaded_file"],
                created_by=request.user,
            )

            try:

                result = create_import_records(batch)

            except ValueError as error:

                batch.status = "failed"

                batch.save(
                    update_fields=["status"]
                )

                messages.error(
                    request,
                    f"Import failed: {error}",
                )

                return redirect("atm-import-upload")

            messages.success(
                request,
                (
                    f"Import completed successfully. "
                    f"{result['created']} records created, "
                    f"{result['skipped']} skipped, "
                    f"{result['ignored']} ignored."
                ),
            )

            return redirect(
                "atm-import-review",
                batch_id=batch.pk,
            )

    else:

        form = ATMImportUploadForm()

    return render(
        request,
        "atms/import_upload.html",
        {
            "form": form,
        },
    )




def add_atm(request):


    if request.method != "POST":

        return JsonResponse(
            {
                "success": False,
                "error": "POST request required",
            },
            status=405,
        )


    # =========================
    # Get form data
    # =========================

    bank_id = request.POST.get("bank")

    governorate = (
        request.POST.get("governorate", "")
        .strip()
    )

    city = (
        request.POST.get("city", "")
        .strip()
    )

    address = (
        request.POST.get("address", "")
        .strip()
    )

    area = (
        request.POST.get("area", "")
        .strip()
    )

    latitude = request.POST.get("latitude")

    longitude = request.POST.get("longitude")

    withdrawal = request.POST.get(
        "withdrawal",
        "false",
    )

    deposit = request.POST.get(
        "deposit",
        "false",
    )

    currency_exchange = request.POST.get(
        "currency_exchange",
        "false",
    )

    status = request.POST.get(
        "status",
        "available",
    )

    source = (
        request.POST.get("source", "")
        .strip()
    )


    # =========================
    # Validate required fields
    # =========================

    if (
        not bank_id
        or not governorate
        or latitude is None
        or longitude is None
    ):

        return JsonResponse(
            {
                "success": False,
                "error":
                    "Bank, governorate, latitude and longitude are required",
            },
            status=400,
        )


    # =========================
    # Validate bank
    # =========================

    try:

        bank = Bank.objects.get(
            pk=bank_id
        )

    except (
        Bank.DoesNotExist,
        ValueError,
    ):

        return JsonResponse(
            {
                "success": False,
                "error": "Invalid bank",
            },
            status=400,
        )


    # =========================
    # Validate coordinates
    # =========================

    try:

        latitude = float(latitude)

        longitude = float(longitude)

    except (
        TypeError,
        ValueError,
    ):

        return JsonResponse(
            {
                "success": False,
                "error":
                    "Latitude and longitude must be valid numbers",
            },
            status=400,
        )


    if not -90 <= latitude <= 90:

        return JsonResponse(
            {
                "success": False,
                "error":
                    "Latitude must be between -90 and 90",
            },
            status=400,
        )


    if not -180 <= longitude <= 180:

        return JsonResponse(
            {
                "success": False,
                "error":
                    "Longitude must be between -180 and 180",
            },
            status=400,
        )


    # =========================
    # Validate status
    # =========================

    valid_statuses = {
        choice[0]
        for choice in ATM.STATUS_CHOICES
    }


    if status not in valid_statuses:

        return JsonResponse(
            {
                "success": False,
                "error": "Invalid ATM status",
            },
            status=400,
        )


    # =========================
    # Convert booleans
    # =========================

    true_values = {
        "true",
        "1",
        "yes",
        "on",
    }


    withdrawal = (
        str(withdrawal).lower()
        in true_values
    )


    deposit = (
        str(deposit).lower()
        in true_values
    )


    currency_exchange = (
        str(currency_exchange).lower()
        in true_values
    )


    # =========================
    # Create ATM
    # =========================


    atm = ATM.objects.create(

        bank=bank,

        governorate=governorate,

        city=city,

        address=address,

        area=area,

        latitude=latitude,

        longitude=longitude,

        withdrawal=withdrawal,

        deposit=deposit,

        currency_exchange=currency_exchange,

        status=status,

        source=source,

        created_by=(
            request.user
            if request.user.is_authenticated
            else None
        ),
    )



    # =========================
    # Response
    # =========================

    return JsonResponse(
        {
            "success": True,

            "id": atm.id,

            "bank": {
                "id": bank.id,
                "name": bank.name,
                "code": bank.code,
            },

            "governorate":
                atm.governorate,

            "city":
                atm.city,

            "address":
                atm.address,

            "area":
                atm.area,

            "latitude":
                atm.latitude,

            "longitude":
                atm.longitude,

            "withdrawal":
                atm.withdrawal,

            "deposit":
                atm.deposit,

            "currency_exchange":
                atm.currency_exchange,

            "status":
                atm.status,

            "source":
                atm.source,
            "verification_status":
                atm.verification_status,

            "verified_at":
                atm.verified_at,

            "verified_by":
                atm.verified_by.username if atm.verified_by else None,
        },
        status=201,
    )



@staff_member_required
def review_atm_import(request, batch_id):

    batch = get_object_or_404(
        ATMImportBatch,
        pk=batch_id,
    )

    records = batch.records.filter(
        review_status="pending"
    ).select_related("bank")

    # Prepare candidate data for the review map.
    records_data = [
        {
            "id": record.id,
            "osm_type": record.osm_type,
            "osm_id": record.osm_id,
            "feature_type": record.feature_type,
            "bank": (
                record.bank.name
                if record.bank
                else "Unknown Bank"
            ),
            "address": record.address,
            "latitude": record.latitude,
            "longitude": record.longitude,
            "withdrawal": record.withdrawal,
            "deposit": record.deposit,
            "currency_exchange": record.currency_exchange,
        }
        for record in records
    ]

    return render(
        request,
        "atms/import_review.html",
        {
            "batch": batch,
            "records": records,
            "records_data": records_data,
        },
    )



@staff_member_required
def approve_atm_import(request, batch_id):

    if request.method != "POST":
        return redirect(
            "atm-import-review",
            batch_id=batch_id,
        )

    selected_ids = request.POST.getlist("selected_records")

    if not selected_ids:
        messages.error(
            request,
            "Please select at least one ATM to import.",
        )
        return redirect(
            "atm-import-review",
            batch_id=batch_id,
        )

    result = approve_import_records(
        batch_id=batch_id,
        selected_ids=selected_ids,
    )

    if not result["processed"]:
        messages.error(
            request,
            "No pending records were selected.",
        )
        return redirect(
            "atm-import-review",
            batch_id=batch_id,
        )

    messages.success(
        request,
        (
            f"{result['processed']} records processed successfully. "
            f"{result['created']} new ATMs created. "
            f"{result['reused']} existing ATMs reused."
        ),
    )

    return redirect(
        "atm-import-review",
        batch_id=batch_id,
    )
