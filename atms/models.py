
from django.conf import settings
from django.db import IntegrityError, models, transaction
from django.utils import timezone


class Bank(models.Model):
    name = models.CharField(max_length=150, unique=True)
    code = models.CharField(max_length=50, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ATM(models.Model):

    GOVERNORATE_CHOICES = [
        ("Cairo", "Cairo"),
        ("Alexandria", "Alexandria"),
        ("Port Said", "Port Said"),
        ("Suez", "Suez"),
        ("Damietta", "Damietta"),
        ("Dakahlia", "Dakahlia"),
        ("Sharqia", "Sharqia"),
        ("Qalyubia", "Qalyubia"),
        ("Kafr El Sheikh", "Kafr El Sheikh"),
        ("Gharbia", "Gharbia"),
        ("Monufia", "Monufia"),
        ("Beheira", "Beheira"),
        ("Ismailia", "Ismailia"),
        ("Giza", "Giza"),
        ("Beni Suef", "Beni Suef"),
        ("Fayoum", "Fayoum"),
        ("Minya", "Minya"),
        ("Assiut", "Assiut"),
        ("Sohag", "Sohag"),
        ("Qena", "Qena"),
        ("Luxor", "Luxor"),
        ("Aswan", "Aswan"),
        ("Red Sea", "Red Sea"),
        ("New Valley", "New Valley"),
        ("Matrouh", "Matrouh"),
        ("North Sinai", "North Sinai"),
        ("South Sinai", "South Sinai"),
    ]

    STATUS_CHOICES = [
        ("available", "Available"),
        ("busy", "Busy"),
        ("offline", "Offline"),
        ("unknown", "Unknown"),
    ]

    bank = models.ForeignKey(
        Bank,
        on_delete=models.PROTECT,
        related_name="atms",
    )

    address = models.CharField(
        max_length=200,
        blank=True,
    )

    area = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
    )

    location_group = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
    )

    governorate = models.CharField(
        max_length=100,
        choices=GOVERNORATE_CHOICES,
        blank=True,
        default="",
        db_index=True,
    )

    city = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
    )

    latitude = models.FloatField(
        null=True,
        blank=True,
    )

    longitude = models.FloatField(
        null=True,
        blank=True,
    )

    withdrawal = models.BooleanField(
        null=True,
        blank=True,
        default=None,
    )

    deposit = models.BooleanField(
        null=True,
        blank=True,
        default=None,
    )

    currency_exchange = models.BooleanField(
        null=True,
        blank=True,
        default=None,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="unknown",
        db_index=True,
    )

    source = models.CharField(
        max_length=255,
        blank=True,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_atms",
    )

    created_by_visitor_id = models.UUIDField(
        null=True,
        blank=True,
        db_index=True,
    )
    last_verified = models.DateField(
        null=True,
        blank=True,
    )

    VERIFICATION_STATUS_CHOICES = [
        ("unverified", "Unverified"),
        ("verified", "Verified"),
        ("needs_review", "Needs Review"),
    ]

    verification_status = models.CharField(
        max_length=20,
        choices=VERIFICATION_STATUS_CHOICES,
        default="unverified",
        db_index=True,
    )

    verified_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_atms",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def get_changes(self):
        if not self.pk:
            return {}

        old = ATM.objects.get(pk=self.pk)

        changes = {}

        fields_to_track = [
            "bank_id",
            "address",
            "area",
            "latitude",
            "longitude",
            "withdrawal",
            "deposit",
            "currency_exchange",
            "status",
            "source",
            "city",
            "governorate",
            "created_by_id",
            "last_verified",
            "verification_status",
            "verified_at",
            "verified_by_id",
        ]

        for field in fields_to_track:
            old_value = getattr(old, field)
            new_value = getattr(self, field)

            if old_value != new_value:
                changes[field] = {
                    "old": old_value,
                    "new": new_value,
                }

        return changes

    def log_changes(
        self,
        changes,
        changed_by=None,
        change_source="system",
    ):
        for field, values in changes.items():
            ATMChangeLog.objects.create(
                atm=self,
                field=field,
                old_value=str(values["old"]),
                new_value=str(values["new"]),
                changed_by=changed_by,
                change_source=change_source,
            )


    def add_verification(self, user):
        if not user or not user.is_authenticated:
            raise ValueError(
                "Only authenticated users can verify an ATM."
            )

        if user.is_staff:
            raise ValueError(
                "Administrators must use admin confirmation."
            )

        try:
            with transaction.atomic():

                atm = ATM.objects.select_for_update().get(
                    pk=self.pk
                )

                if atm.verification_status == "verified":
                    raise ValueError(
                        "This ATM is already verified."
                    )

                if atm.created_by_id == user.id:
                    raise ValueError(
                        "You cannot verify an ATM that you submitted."
                    )

                if atm.verifications.filter(user=user).exists():
                    raise ValueError(
                        "You have already verified this ATM."
                    )

                ATMVerification.objects.create(
                    atm=atm,
                    user=user,
                )

                verification_count = atm.verifications.count()

                if verification_count >= 2:

                    atm.verification_status = "verified"
                    atm.verified_at = timezone.now()
                    atm.verified_by = None

                    atm.save(
                        changed_by=user,
                        change_source="community_verification",
                    )

                self.verification_status = atm.verification_status
                self.verified_at = atm.verified_at
                self.verified_by = atm.verified_by

        except IntegrityError:
            raise ValueError(
                "You have already verified this ATM."
            )

        return verification_count


    def verify(self, user=None):

        if (
            not user
            or not user.is_authenticated
            or not user.is_staff
        ):
            raise ValueError(
                "Only administrators can directly verify an ATM."
            )

        with transaction.atomic():

            atm = ATM.objects.select_for_update().get(
                pk=self.pk
            )

            if atm.verification_status == "verified":
                raise ValueError(
                    "This ATM is already verified."
                )

            atm.verification_status = "verified"
            atm.verified_at = timezone.now()
            atm.verified_by = user

            atm.save(
                changed_by=user,
                change_source="admin_confirmation",
            )

            self.verification_status = atm.verification_status
            self.verified_at = atm.verified_at
            self.verified_by = atm.verified_by

    def mark_needs_review(self, change_source="system"):

        if self.verification_status == "needs_review":
            return

        self.verification_status = "needs_review"

        self.save(
            change_source=change_source,
        )
    def save(
        self,
        *args,
        changed_by=None,
        change_source="system",
        **kwargs,
    ):
        changes = self.get_changes()

        super().save(*args, **kwargs)

        if changes:
            self.log_changes(
                changes,
                changed_by=changed_by,
                change_source=change_source,
            )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        location = (
            self.address
            or self.area
            or f"ATM #{self.pk}"
        )

        return f"{self.bank.name} - {location}"


class ATMChangeLog(models.Model):
    atm = models.ForeignKey(
        ATM,
        on_delete=models.CASCADE,
        related_name="change_logs",
    )

    field = models.CharField(
        max_length=50,
    )

    old_value = models.TextField(
        blank=True,
    )

    new_value = models.TextField(
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="atm_changes",
    )

    change_source = models.CharField(
        max_length=100,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"{self.atm} - "
            f"{self.field}: "
            f"{self.old_value} -> "
            f"{self.new_value}"
        )


class ATMSubmission(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="atm_submissions",
    )

    bank = models.ForeignKey(
        Bank,
        on_delete=models.PROTECT,
        related_name="submissions",
    )

    address = models.CharField(
        max_length=200,
        blank=True,
    )

    area = models.CharField(
        max_length=100,
        blank=True,
    )

    latitude = models.FloatField(
        null=True,
        blank=True,
    )

    longitude = models.FloatField(
        null=True,
        blank=True,
    )

    withdrawal = models.BooleanField(
        default=True,
    )

    deposit = models.BooleanField(
        default=False,
    )

    currency_exchange = models.BooleanField(
        default=False,
    )

    notes = models.TextField(
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
        db_index=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_atm_submissions",
    )

    rejection_reason = models.TextField(
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def approve(self, reviewer):
        if self.status != "pending":
            raise ValueError(
                "Only pending submissions can be approved."
            )

        with transaction.atomic():

            nearby_atm = ATM.objects.filter(
                bank=self.bank,
                latitude__gte=self.latitude - 0.001,
                latitude__lte=self.latitude + 0.001,
                longitude__gte=self.longitude - 0.001,
                longitude__lte=self.longitude + 0.001,
            ).first()

            if nearby_atm:
                atm = nearby_atm
                created = False

            else:
                atm = ATM.objects.create(
                    bank=self.bank,
                    address=self.address,
                    area=self.area,
                    latitude=self.latitude,
                    longitude=self.longitude,
                    withdrawal=self.withdrawal,
                    deposit=self.deposit,
                    currency_exchange=self.currency_exchange,
                    status="available",
                    source="customer_submission",
                    created_by=self.submitted_by,
                )

                created = True

            self.status = "approved"
            self.reviewed_at = timezone.now()
            self.reviewed_by = reviewer

            self.save(
                update_fields=[
                    "status",
                    "reviewed_at",
                    "reviewed_by",
                ]
            )

            return atm, created

    def reject(self, reviewer, reason):
        if self.status != "pending":
            raise ValueError(
                "Only pending submissions can be rejected."
            )

        self.status = "rejected"
        self.rejection_reason = reason.strip()
        self.reviewed_at = timezone.now()
        self.reviewed_by = reviewer

        self.save(
            update_fields=[
                "status",
                "rejection_reason",
                "reviewed_at",
                "reviewed_by",
            ]
        )

    def __str__(self):
        location = (
            self.address
            or self.area
            or "Unknown location"
        )

        return f"{self.bank.name} - {location} ({self.status})"


class ATMVerification(models.Model):
    atm = models.ForeignKey(
        ATM,
        on_delete=models.CASCADE,
        related_name="verifications",
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="atm_verifications",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["atm", "user"],
                name="unique_atm_verification",
            )
        ]

        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} verified {self.atm}"




    
class ATMReport(models.Model):

    LOCATION_STATUS_CHOICES = [
        ("present", "ATM Found"),
        ("not_found", "ATM Not Found"),
        ("not_checked", "Location Not Checked"),
    ]

    location_status = models.CharField(
        max_length=20,
        choices=LOCATION_STATUS_CHOICES,
        default="not_checked",
        db_index=True,
    )

    withdrawal_available = models.BooleanField(
        null=True,
        blank=True,
        default=None,
    )

    deposit_available = models.BooleanField(
        null=True,
        blank=True,
        default=None,
    )

    currency_exchange_available = models.BooleanField(
        null=True,
        blank=True,
        default=None,
    )


    CASH_STATUS_CHOICES = [
        ("available", "Cash Available"),
        ("unavailable", "No Cash Available"),
        ("not_checked", "Cash Not Checked"),
    ]

    STATUS_CHOICES = [
        ("available", "Working Normally"),
        ("busy", "Busy"),
        ("offline", "Out of Service"),
        ("unknown", "Unknown"),
    ]

    atm = models.ForeignKey(
        ATM,
        on_delete=models.CASCADE,
        related_name="reports",
    )

    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="atm_reports",
    )

    cash_status = models.CharField(
        max_length=20,
        choices=CASH_STATUS_CHOICES,
        default="not_checked",
        db_index=True,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="unknown",
        db_index=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"Report for {self.atm} - "
            f"{self.status} - {self.cash_status}"
        )



class ATMServiceAttempt(models.Model):

    SERVICE_CHOICES = [
        ("withdrawal", "Withdrawal"),
        ("deposit", "Deposit"),
    ]

    OUTCOME_CHOICES = [
        ("success", "Success"),
        ("failed", "Failed"),
        ("not_tried", "Not Tried"),
    ]

    FAILURE_REASON_CHOICES = [
        ("no_cash", "No Cash"),
        ("service_unavailable", "Service Unavailable"),
        ("card_issue", "Card Issue"),
        ("technical_error", "Technical Error"),
        ("other", "Other"),
    ]

    atm = models.ForeignKey(
        ATM,
        on_delete=models.CASCADE,
        related_name="service_attempts",
    )

    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="atm_service_attempts",
    )

    service = models.CharField(
        max_length=20,
        choices=SERVICE_CHOICES,
        db_index=True,
    )

    outcome = models.CharField(
        max_length=20,
        choices=OUTCOME_CHOICES,
        db_index=True,
    )

    failure_reason = models.CharField(
        max_length=30,
        choices=FAILURE_REASON_CHOICES,
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"ATM #{self.atm_id} - "
            f"{self.service} - {self.outcome}"
        )



class ATMVisit(models.Model):

    STATUS_CHOICES = [
        ("pending", "Pending Feedback"),
        ("completed", "Feedback Completed"),
    ]

    atm = models.ForeignKey(
        ATM,
        on_delete=models.CASCADE,
        related_name="visits",
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="atm_visits",
    )

    visitor_id = models.UUIDField(
        null=True,
        blank=True,
        db_index=True,
    )

    started_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
    )

    feedback_due_at = models.DateTimeField(
        db_index=True,
    )

    completed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
        db_index=True,
    )

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"Visit to ATM #{self.atm_id} by {self.user}"
    




class ATMCustomerFeedback(models.Model):

    LOCATION_CHOICES = [
        ("present", "ATM Is Present"),
        ("not_found", "ATM Not Found"),
    ]

    STATUS_CHOICES = [
        ("available", "Working Normally"),
        ("busy", "Busy"),
        ("offline", "Out of Service"),
    ]

    atm = models.ForeignKey(
        ATM,
        on_delete=models.CASCADE,
        related_name="customer_feedback",
    )

    visit = models.OneToOneField(
        "ATMVisit",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="feedback",
    )

    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="atm_customer_feedback",
    )

    bank = models.ForeignKey(
        Bank,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="customer_feedback",
    )

    location_status = models.CharField(
        max_length=20,
        choices=LOCATION_CHOICES,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        blank=True,
        default="",
    )

    withdrawal_available = models.BooleanField(
        null=True,
        blank=True,
    )

    deposit_available = models.BooleanField(
        null=True,
        blank=True,
    )

    currency_exchange_available = models.BooleanField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"Customer feedback for ATM #{self.atm_id} "
            f"- {self.location_status}"
        )



class ATMImportBatch(models.Model):

    STATUS_CHOICES = [
        ("uploaded", "Uploaded"),
        ("reviewing", "Under Review"),
        ("approved", "Approved"),
        ("imported", "Imported"),
        ("failed", "Failed"),
    ]

    area_name = models.CharField(
        max_length=150,
    )

    governorate = models.CharField(
        max_length=100,
        choices=ATM.GOVERNORATE_CHOICES,
        blank=True,
        default="",
    )

    source = models.CharField(
        max_length=100,
        default="OpenStreetMap",
    )

    uploaded_file = models.FileField(
        upload_to="atm_imports/%Y/%m/",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="atm_import_batches",
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="uploaded",
        db_index=True,
    )

    imported_count = models.PositiveIntegerField(
        default=0,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    imported_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.area_name} - {self.created_at:%Y-%m-%d}"



class ATMImportRecord(models.Model):

    REVIEW_STATUS_CHOICES = [
        ("pending", "Pending Review"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("imported", "Imported"),
    ]

    batch = models.ForeignKey(
        ATMImportBatch,
        on_delete=models.CASCADE,
        related_name="records",
    )

    osm_type = models.CharField(
        max_length=20,
        blank=True,
    )

    osm_id = models.CharField(
        max_length=50,
        blank=True,
    )

    feature_type = models.CharField(
        max_length=50,
        blank=True,
    )

    bank = models.ForeignKey(
        Bank,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="import_records",
    )

    address = models.CharField(
        max_length=255,
        blank=True,
    )

    latitude = models.FloatField()
    longitude = models.FloatField()

    withdrawal = models.BooleanField(
        null=True,
        blank=True,
        default=None,
    )

    deposit = models.BooleanField(
        null=True,
        blank=True,
        default=None,
    )

    currency_exchange = models.BooleanField(
        null=True,
        blank=True,
        default=None,
    )

    raw_data = models.JSONField(
        default=dict,
        blank=True,
    )

    review_status = models.CharField(
        max_length=20,
        choices=REVIEW_STATUS_CHOICES,
        default="pending",
        db_index=True,
    )

    review_note = models.TextField(
        blank=True,
    )

    atm = models.ForeignKey(
        ATM,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="import_records",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["id"]

        constraints = [
            models.UniqueConstraint(
                fields=["batch", "osm_type", "osm_id"],
                condition=~models.Q(osm_id=""),
                name="unique_osm_object_per_import_batch",
            )
        ]

    def __str__(self):
        return (
            f"Import candidate #{self.pk} "
            f"- {self.batch.area_name}"
        )
