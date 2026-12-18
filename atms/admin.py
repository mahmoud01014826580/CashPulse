from django.contrib import admin, messages
from django.shortcuts import render
from django import forms
from collections import defaultdict
from django.urls import path, reverse
from django.shortcuts import redirect
from django.core.exceptions import PermissionDenied
from atms.services.osm_import import approve_import_records
from django.urls import reverse
from django.utils.html import format_html

from atms.services.osm_import import (
    approve_import_records,
    create_import_records,
)
from .models import (
    ATM, 
    Bank, 
    ATMReport, 
    ATMSubmission,
    ATMImportBatch,
    ATMImportRecord,
    ATMCustomerFeedback, 
    )


@admin.register(Bank)
class BankAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "created_at",
    )

    search_fields = (
        "name",
        "code",
    )



@admin.register(ATM)
class ATMAdmin(admin.ModelAdmin):
    list_display = (
        "bank",
        "address",
        "area",
        "status",
        "verification_status",
        "withdrawal",
        "deposit",
        "currency_exchange",
        "last_verified",
    )

    list_filter = (
        "bank",
        "status",
        "verification_status",
        "withdrawal",
        "deposit",
        "currency_exchange",
        "area",
    )

    search_fields = (
        "address",
        "area",
        "bank__name",
        "bank__code",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
        "verification_status",
        "verified_at",
        "verified_by",
    )

    def save_model(self, request, obj, form, change):

        is_new = not change

        super().save_model(
            request,
            obj,
            form,
            change
        )

        if is_new:

            total_atms = ATM.objects.count()

            self.message_user(
                request,
                (
                    f"ATM added successfully! "
                    f"ATM ID: {obj.id} | "
                    f"Total ATMs in database: {total_atms}"
                ),
                messages.SUCCESS,
            )

    actions = (
        "confirm_atms",
    )    

    @admin.action(description="Confirm selected ATMs")
    def confirm_atms(self, request, queryset):

        confirmed_count = 0
        already_verified_count = 0
        error_count = 0

        for atm in queryset:

            if atm.verification_status == "verified":
                already_verified_count += 1
                continue

            try:
                atm.verify(user=request.user)
                confirmed_count += 1

            except ValueError:
                error_count += 1

        if confirmed_count:
            self.message_user(
                request,
                f"{confirmed_count} ATM(s) confirmed successfully.",
                messages.SUCCESS,
            )

        if already_verified_count:
            self.message_user(
                request,
                f"{already_verified_count} ATM(s) were already verified.",
                messages.WARNING,
            )

        if error_count:
            self.message_user(
                request,
                f"{error_count} ATM(s) could not be confirmed.",
                messages.ERROR,
            )




class RejectionReasonForm(forms.Form):
    reason = forms.CharField(
        label="Rejection reason",
        widget=forms.Textarea,
        required=True,
    )


@admin.register(ATMSubmission)
class ATMSubmissionAdmin(admin.ModelAdmin):

    actions = (
        "approve_submissions",
        "reject_submissions",
    )
    list_display = (
        "bank",
        "address",
        "area",
        "submitted_by",
        "status",
        "created_at",
        "reviewed_at",
    )

    list_filter = (
        "status",
        "bank",
        "created_at",
    )

    search_fields = (
        "address",
        "area",
        "bank__name",
        "submitted_by__username",
    )

    readonly_fields = (
        "submitted_by",
        "created_at",
        "reviewed_at",
        "reviewed_by",
    )

    def save_model(self, request, obj, form, change):
        if not change:
            obj.submitted_by = request.user

        super().save_model(request, obj, form, change)

    @admin.action(description="Approve selected submissions")
    def approve_submissions(self, request, queryset):
        
        approved_count = 0
        duplicate_count = 0
        error_count = 0

        for submission in queryset:

            if submission.status != "pending":
                continue

            try:
                atm, created = submission.approve(request.user)

                if created:
                    approved_count += 1
                else:
                    duplicate_count += 1

            except ValueError:
                error_count += 1

        if approved_count:
            self.message_user(
                request,
                f"{approved_count} submission(s) approved and ATM created.",
                messages.SUCCESS,
            )

        if duplicate_count:
            self.message_user(
                request,
                f"{duplicate_count} submission(s) approved using existing ATM.",
                messages.WARNING,
            )

        if error_count:
            self.message_user(
                request,
                f"{error_count} submission(s) could not be processed.",
                messages.ERROR,
            )

    def reject_submissions(self, request, queryset):
        if "apply" in request.POST:
            form = RejectionReasonForm(request.POST)

            if form.is_valid():
                reason = form.cleaned_data["reason"]
                rejected_count = 0

                for submission in queryset:
                    if submission.status != "pending":
                        continue

                    submission.reject(
                        request.user,
                        reason,
                    )

                    rejected_count += 1

                if rejected_count:
                    self.message_user(
                        request,
                        f"{rejected_count} submission(s) rejected.",
                        messages.WARNING,
                    )

                return None

        else:
            form = RejectionReasonForm()

        context = {
            "form": form,
            "queryset": queryset,
            "action_name": "reject_submissions",
        }

        return render(
            request,
            "admin/atms/atmSubmission/reject_confirmation.html",
            context,
        )

@admin.register(ATMReport)
class ATMReportAdmin(admin.ModelAdmin):

    list_display = (
        "atm",
        "reported_by",
        "location_status",
        "withdrawal_available",
        "deposit_available",
        "currency_exchange_available",
        "cash_status",
        "status",
        "created_at",
    )

    list_filter = (
        "location_status",
        "withdrawal_available",
        "deposit_available",
        "currency_exchange_available",
        "cash_status",
        "status",
        "created_at",
    )

    search_fields = (
        "atm__bank__name",
        "atm__address",
        "reported_by__username",
    )

    readonly_fields = (
        "created_at",
    )

    ordering = (
        "-created_at",
    )    


@admin.register(ATMCustomerFeedback)
class ATMCustomerFeedbackAdmin(admin.ModelAdmin):

    list_display = (
        "atm",
        "reported_by",
        "location_status",
        "status",
        "withdrawal_available",
        "deposit_available",
        "currency_exchange_available",
        "created_at",
    )

    list_filter = (
        "location_status",
        "status",
        "withdrawal_available",
        "deposit_available",
        "currency_exchange_available",
        "created_at",
    )

    search_fields = (
        "atm__bank__name",
        "atm__address",
        "reported_by__username",
    )

    readonly_fields = (
        "created_at",
    )

    ordering = (
        "-created_at",
    )    


class ATMImportRecordInline(admin.TabularInline):
    model = ATMImportRecord
    extra = 0
    can_delete = False

    fields = (
        "osm_type",
        "osm_id",
        "feature_type",
        "bank",
        "address",
        "latitude",
        "longitude",
        "review_status",
    )

    readonly_fields = fields



@admin.register(ATMImportBatch)
class ATMImportBatchAdmin(admin.ModelAdmin):

    change_form_template = (
        "admin/atms/atmimportbatch/change_form.html"
    )

    list_display = (
        "area_name",
        "governorate",
        "source",
        "status",
        "imported_count",
        "created_by",
        "created_at",
    )

    list_filter = (
        "status",
        "governorate",
        "source",
        "created_at",
    )

    search_fields = (
        "area_name",
        "created_by__username",
    )

    readonly_fields = (
        "created_by",
        "status",
        "imported_count",
        "created_at",
        "reviewed_at",
        "imported_at",
    )

    inlines = (ATMImportRecordInline,)

    def get_urls(self):
        custom_urls = [
            path(
                "<path:object_id>/generate-import-records/",
                self.admin_site.admin_view(
                    self.generate_import_records_view
                ),
                name="atms_atmimportbatch_generate_records",
            ),
        ]

        return custom_urls + super().get_urls()

    def generate_import_records_view(self, request, object_id):

        batch = self.get_object(request, object_id)

        if batch is None:
            self.message_user(
                request,
                "Import batch not found.",
                messages.ERROR,
            )
            return redirect(
                "admin:atms_atmimportbatch_changelist"
            )

        if not self.has_change_permission(request, batch):
            raise PermissionDenied

        try:
            result = create_import_records(batch)

            batch.refresh_from_db()

            self.message_user(
                request,
                (
                    f"Created: {result['created']} | "
                    f"Skipped: {result['skipped']} | "
                    f"Ignored: {result['ignored']} | "
                    f"Total records: {batch.records.count()}"
                ),
                messages.SUCCESS,
            )

        except Exception as exc:
            self.message_user(
                request,
                f"Import generation failed: {exc}",
                messages.ERROR,
            )

        return redirect(
            "admin:atms_atmimportbatch_change",
            object_id=batch.pk,
        )



@admin.register(ATMImportRecord)
class ATMImportRecordAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "osm_type",
        "osm_id",
        "feature_type",
        "bank",
        "address",
        "latitude",
        "longitude",
        "review_status",
    )

    list_filter = (
        "batch",
        "review_status",
        "feature_type",
        "osm_type",
    )

    search_fields = (
        "osm_id",
        "address",
        "batch__area_name",
        "bank__name",
    )

    readonly_fields = (
        "batch",
        "osm_type",
        "osm_id",
        "feature_type",
        "bank",
        "address",
        "latitude",
        "longitude",
        "withdrawal",
        "deposit",
        "currency_exchange",
        "raw_data",
        "atm",
        "created_at",
    )

    actions = (
        "approve_selected_records",
    )

    def get_queryset(self, request):
        queryset = super().get_queryset(request)

        # Show pending records by default.
        # Other statuses remain accessible through the filter.
        if "review_status__exact" not in request.GET:
            queryset = queryset.filter(
                review_status="pending"
            )

        return queryset

    @admin.action(
        description="Approve selected pending ATM import records"
    )
    def approve_selected_records(self, request, queryset):

        grouped_records = defaultdict(list)

        pending_records = queryset.filter(
            review_status="pending"
        )

        for batch_id, record_id in pending_records.values_list(
            "batch_id",
            "id",
        ):
            grouped_records[batch_id].append(record_id)

        if not grouped_records:
            self.message_user(
                request,
                "No pending records were selected.",
                messages.WARNING,
            )
            return

        processed_count = 0
        created_count = 0
        reused_count = 0

        for batch_id, record_ids in grouped_records.items():

            result = approve_import_records(
                batch_id=batch_id,
                selected_ids=record_ids,
            )

            processed_count += result["processed"]
            created_count += result["created"]
            reused_count += result["reused"]

        self.message_user(
            request,
            (
                f"{processed_count} records processed. "
                f"{created_count} new ATMs created. "
                f"{reused_count} existing ATMs reused."
            ),
            messages.SUCCESS,
        )
