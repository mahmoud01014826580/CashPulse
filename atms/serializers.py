from rest_framework import serializers

from .models import (
    ATM,
    Bank,
    ATMVisit,
    ATMReport,
    ATMSubmission,
    ATMServiceAttempt,
    ATMCustomerFeedback,
)

class BankSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bank
        fields = [
            "id",
            "name",
            "code",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
        ]



class ATMSerializer(serializers.ModelSerializer):
    bank = serializers.PrimaryKeyRelatedField(
        queryset=Bank.objects.all()
    )

    verification_count = serializers.SerializerMethodField()
    latest_report = serializers.SerializerMethodField()
    withdrawal_latest_report = serializers.SerializerMethodField()
    deposit_latest_report = serializers.SerializerMethodField()
    currency_exchange_latest_report = serializers.SerializerMethodField()

    class Meta:
        model = ATM
        fields = [
            "id",
            "bank",
            "address",
            "area",
            "latitude",
            "longitude",
            "withdrawal",
            "deposit",
            "currency_exchange",
            "status",
            "source",
            "created_by",
            "verification_status",
            "verification_count",
            "latest_report",
            "withdrawal_latest_report",
            "deposit_latest_report",
            "currency_exchange_latest_report",
            "last_verified",
            "verified_at",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "created_by",
            "verification_status",
            "verification_count",
            "verified_at",
            "created_at",
            "updated_at",
        ]

    def get_verification_count(self, obj):
        return obj.verifications.count()

    def get_latest_report(self, obj):
        report = obj.reports.order_by("-created_at").first()

        if report is None:
            return None

        return {
            "cash_status": report.cash_status,
            "status": report.status,
            "created_at": report.created_at,
        }

    def _get_latest_service_report(self, obj, service):
        from .models import ATMCustomerFeedback, ATMReport

        field_name = f"{service}_available"

        feedback = (
            ATMCustomerFeedback.objects.filter(
                atm=obj,
                location_status="present",
            )
            .exclude(**{f"{field_name}__isnull": True})
            .order_by("-created_at")
            .first()
        )

        report = (
            ATMReport.objects.filter(
                atm=obj,
                location_status="present",
            )
            .exclude(**{f"{field_name}__isnull": True})
            .order_by("-created_at")
            .first()
        )

        candidates = [
            item for item in (feedback, report)
            if item is not None
        ]

        if not candidates:
            return None

        latest = max(
            candidates,
            key=lambda item: item.created_at,
        )

        return {
            "available": getattr(latest, field_name),
            "created_at": latest.created_at,
        }

    def get_withdrawal_latest_report(self, obj):
        return self._get_latest_service_report(obj, "withdrawal")

    def get_deposit_latest_report(self, obj):
        return self._get_latest_service_report(obj, "deposit")

    def get_currency_exchange_latest_report(self, obj):
        return self._get_latest_service_report(
            obj,
            "currency_exchange",
        )

    def validate_latitude(self, value):
        if not -90 <= value <= 90:
            raise serializers.ValidationError(
                "Latitude must be between -90 and 90."
            )
        return value

    def validate_longitude(self, value):
        if not -180 <= value <= 180:
            raise serializers.ValidationError(
                "Longitude must be between -180 and 180."
            )
        return value


class ATMSubmissionSerializer(serializers.ModelSerializer):
    submitted_by = serializers.PrimaryKeyRelatedField(
        read_only=True
    )

    bank = serializers.PrimaryKeyRelatedField(
        queryset=Bank.objects.all()
    )

    class Meta:
        model = ATMSubmission
        fields = [
            "id",
            "submitted_by",
            "bank",
            "address",
            "area",
            "latitude",
            "longitude",
            "withdrawal",
            "deposit",
            "currency_exchange",
            "notes",
            "status",
            "created_at",
            "reviewed_at",
            "reviewed_by",
            "rejection_reason",
        ]

        read_only_fields = [
            "id",
            "submitted_by",
            "status",
            "created_at",
            "reviewed_at",
            "reviewed_by",
            "rejection_reason",
        ]

    def validate_latitude(self, value):
        if not -90 <= value <= 90:
            raise serializers.ValidationError(
                "Latitude must be between -90 and 90."
            )
        return value

    def validate_longitude(self, value):
        if not -180 <= value <= 180:
            raise serializers.ValidationError(
                "Longitude must be between -180 and 180."
            )
        return value   



class ATMReportSerializer(serializers.ModelSerializer):

    class Meta:
        model = ATMReport
        fields = [
            "id",
            "atm",
            "location_status",
            "withdrawal_available",
            "deposit_available",
            "currency_exchange_available",
            "cash_status",
            "status",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "atm",
            "created_at",
        ]

    def validate(self, attrs):
        location_status = attrs.get(
            "location_status",
            "not_checked",
        )

        withdrawal = attrs.get(
            "withdrawal_available",
        )

        deposit = attrs.get(
            "deposit_available",
        )

        currency_exchange = attrs.get(
            "currency_exchange_available",
        )

        if location_status == "not_found":
            if (
                withdrawal is not None
                or deposit is not None
                or currency_exchange is not None
            ):
                raise serializers.ValidationError({
                    "location_status": (
                        "Service availability cannot be reported "
                        "when the ATM was not found."
                    )
                })

        return attrs



class ATMServiceAttemptSerializer(serializers.ModelSerializer):

    class Meta:
        model = ATMServiceAttempt

        fields = [
            "id",
            "atm",
            "service",
            "outcome",
            "failure_reason",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "atm",
            "created_at",
        ]

    def validate(self, attrs):
        service = attrs.get("service")
        outcome = attrs.get("outcome")
        failure_reason = attrs.get("failure_reason", "")

        if outcome != "failed" and failure_reason:
            raise serializers.ValidationError({
                "failure_reason":
                    "A failure reason is only allowed when the outcome is failed."
            })

        return attrs



class ATMCustomerFeedbackSerializer(serializers.ModelSerializer):

    visit = serializers.PrimaryKeyRelatedField(
        queryset=ATMVisit.objects.all(),
        write_only=True,
    )

    bank = serializers.PrimaryKeyRelatedField(
        queryset=Bank.objects.all(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = ATMCustomerFeedback

        fields = [
            "id",
            "atm",
            "visit",
            "reported_by",
            "bank",
            "location_status",
            "status",
            "withdrawal_available",
            "deposit_available",
            "currency_exchange_available",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "atm",
            "reported_by",
            "created_at",
        ]

    def validate(self, attrs):

        location_status = attrs.get("location_status")
        status = attrs.get("status", "")
        bank = attrs.get("bank")

        withdrawal = attrs.get("withdrawal_available")
        deposit = attrs.get("deposit_available")
        currency_exchange = attrs.get(
            "currency_exchange_available"
        )

        if location_status == "not_found":

            if (
                bank is not None
                or status
                or withdrawal is not None
                or deposit is not None
                or currency_exchange is not None
            ):
                raise serializers.ValidationError({
                    "location_status": (
                        "When the ATM is not found, "
                        "bank, status, and services must be omitted."
                    )
                })

            return attrs

        if location_status == "present":

            if bank is None:
                raise serializers.ValidationError({
                    "bank": "Please select the ATM bank."
                })

            if status:
                valid_statuses = {
                    choice[0]
                    for choice in ATMCustomerFeedback.STATUS_CHOICES
                }

                if status not in valid_statuses:
                    raise serializers.ValidationError({
                        "status": "Invalid ATM status."
                    })

            if (
                not status
                and withdrawal is None
                and deposit is None
                and currency_exchange is None
            ):
                raise serializers.ValidationError({
                    "feedback": (
                        "Provide an ATM status or a report "
                        "for at least one service."
                    )
                })

        return attrs




class ATMVisitSerializer(serializers.ModelSerializer):

    class Meta:
        model = ATMVisit
        fields = [
            "id",
            "atm",
            "started_at",
            "feedback_due_at",
            "completed_at",
            "status",
        ]

        read_only_fields = fields    
