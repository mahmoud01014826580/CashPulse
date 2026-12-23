from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from django.db import IntegrityError
from django.urls import reverse
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status
from atms.models import (
    ATM,
    Bank,
    ATMVisit,
    ATMChangeLog,
    ATMReport,
    ATMCustomerFeedback,
)

from atms.services.report_approval import (
    get_confirmed_value,
    apply_confirmed_values,
)


User = get_user_model()



class ATMVerificationTest(TestCase):

    def setUp(self):
        self.user_a = User.objects.create_user(
            username="user_a",
            password="testpass123",
        )

        self.user_b = User.objects.create_user(
            username="user_b",
            password="testpass123",
        )

        self.bank = Bank.objects.create(
            name="Test Bank",
            code="TEST",
        )

        self.atm = ATM.objects.create(
            bank=self.bank,
            latitude=30.585458,
            longitude=32.262538,
            created_by=self.user_a,
        )

    def test_user_can_verify_atm(self):
        count = self.atm.add_verification(self.user_b)

        self.assertEqual(count, 1)

    def test_creator_cannot_verify_own_atm(self):
        with self.assertRaises(ValueError):
            self.atm.add_verification(self.user_a)

    def test_user_cannot_verify_same_atm_twice(self):
        self.atm.add_verification(self.user_b)

        with self.assertRaises(ValueError):
            self.atm.add_verification(self.user_b)

    def test_database_prevents_duplicate_verification(self):
        self.atm.add_verification(self.user_b)

        with self.assertRaises(IntegrityError):
            self.atm.verifications.create(
                user=self.user_b
            )

    def test_atm_becomes_verified_after_two_confirmations(self):
        user_c = User.objects.create_user(
            username="user_c",
            password="testpass123",
        )

        self.atm.add_verification(self.user_b)

        count = self.atm.add_verification(user_c)

        self.assertEqual(count, 2)

        self.atm.refresh_from_db()

        self.assertEqual(
            self.atm.verification_status,
            "verified",
        )

        self.assertIsNotNone(self.atm.verified_at)


class ATMDetailPermissionTest(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="normal_user",
            password="testpass123",
        )

        self.admin = User.objects.create_user(
            username="admin_user",
            password="testpass123",
            is_staff=True,
        )

        self.bank = Bank.objects.create(
            name="Permission Test Bank",
            code="PERMISSION_TEST",
        )

        self.atm = ATM.objects.create(
            bank=self.bank,
            latitude=30.585458,
            longitude=32.262538,
            created_by=self.user,
        )

        self.client = APIClient()

        self.url = reverse(
            "atm-detail",
            kwargs={"pk": self.atm.pk},
        )

    def test_anonymous_user_can_view_atm(self):
        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_normal_user_cannot_update_atm(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            self.url,
            {"address": "Updated Address"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_normal_user_cannot_delete_atm(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.delete(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_update_atm(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.patch(
            self.url,
            {"address": "Updated Address"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_admin_can_delete_atm(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.delete(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT,
        )

        self.assertFalse(
            ATM.objects.filter(pk=self.atm.pk).exists()
        )


class ATMReportApprovalTest(TestCase):

    def setUp(self):
        self.user_a = User.objects.create_user(
            username="report_user_a",
            password="testpass123",
        )

        self.user_b = User.objects.create_user(
            username="report_user_b",
            password="testpass123",
        )

        self.bank = Bank.objects.create(
            name="Approval Test Bank",
            code="APPROVAL_TEST",
        )

        self.atm = ATM.objects.create(
            bank=self.bank,
            latitude=30.585458,
            longitude=32.262538,
            created_by=self.user_a,
        )

    def test_two_users_agree_on_busy_status(self):
        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="busy",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_b,
            location_status="present",
            status="busy",
        )

        changed_fields = apply_confirmed_values(self.atm)

        self.atm.refresh_from_db()

        self.assertEqual(self.atm.status, "busy")
        self.assertEqual(len(changed_fields), 1)

        self.assertEqual(
            changed_fields[0]["field"],
            "status",
        )

        self.assertEqual(
            changed_fields[0]["changed_by"],
            self.user_b,
        )

        self.assertTrue(
            ATMChangeLog.objects.filter(
                atm=self.atm,
                field="status",
                old_value="unknown",
                new_value="busy",
                changed_by=self.user_b,
                change_source="community_consensus",
            ).exists()
        )

    def test_different_status_reports_are_not_approved(self):
        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="busy",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_b,
            location_status="present",
            status="available",
        )

        confirmed_value, confirming_report = get_confirmed_value(
            self.atm,
            "status",
        )

        self.assertIsNone(confirmed_value)
        self.assertIsNone(confirming_report)

        self.atm.refresh_from_db()

        self.assertEqual(self.atm.status, "unknown")

    def test_same_user_cannot_confirm_twice(self):
        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="busy",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="busy",
        )

        confirmed_value, confirming_report = get_confirmed_value(
            self.atm,
            "status",
        )

        self.assertIsNone(confirmed_value)
        self.assertIsNone(confirming_report)

        self.atm.refresh_from_db()

        self.assertEqual(self.atm.status, "unknown")

    def test_reports_from_different_models_are_combined(self):
        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="busy",
        )

        ATMCustomerFeedback.objects.create(
            atm=self.atm,
            reported_by=self.user_b,
            location_status="present",
            status="busy",
        )

        confirmed_value, confirming_report = get_confirmed_value(
            self.atm,
            "status",
        )

        self.assertEqual(confirmed_value, "busy")

        self.assertEqual(
            confirming_report.reported_by_id,
            self.user_b.pk,
        )

    def test_anonymous_report_does_not_break_confirmation_sequence(self):
        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="busy",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=None,
            location_status="present",
            status="available",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_b,
            location_status="present",
            status="busy",
        )

        confirmed_value, confirming_report = get_confirmed_value(
            self.atm,
            "status",
        )

        self.assertEqual(confirmed_value, "busy")

        self.assertEqual(
            confirming_report.reported_by_id,
            self.user_b.pk,
        )

        self.assertEqual(
            ATMReport.objects.filter(
                atm=self.atm,
                reported_by__isnull=True,
            ).count(),
            1,
        )

    def test_null_service_report_does_not_break_confirmation_sequence(self):
        user_c = User.objects.create_user(
            username="report_user_c",
            password="testpass123",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            withdrawal_available=True,
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_b,
            location_status="present",
            withdrawal_available=None,
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=user_c,
            location_status="present",
            withdrawal_available=True,
        )

        confirmed_value, confirming_report = get_confirmed_value(
            self.atm,
            "withdrawal",
        )

        self.assertIs(confirmed_value, True)

        self.assertEqual(
            confirming_report.reported_by_id,
            user_c.pk,
        )

    def test_not_found_report_does_not_break_confirmation_sequence(self):
        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="busy",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_b,
            location_status="not_found",
            status="available",
        )

        user_c = User.objects.create_user(
            username="report_user_c",
            password="testpass123",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=user_c,
            location_status="present",
            status="busy",
        )

        confirmed_value, confirming_report = get_confirmed_value(
            self.atm,
            "status",
        )

        self.assertEqual(confirmed_value, "busy")

        self.assertEqual(
            confirming_report.reported_by_id,
            user_c.pk,
        )

    def test_status_and_services_are_approved_independently(self):
        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="busy",
            withdrawal_available=True,
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_b,
            location_status="present",
            status="busy",
            withdrawal_available=False,
        )

        apply_confirmed_values(self.atm)

        self.atm.refresh_from_db()

        self.assertEqual(self.atm.status, "busy")
        self.assertIsNone(self.atm.withdrawal)

    def test_third_report_resolves_previous_disagreement(self):
        user_c = User.objects.create_user(
            username="report_user_c",
            password="testpass123",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="busy",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_b,
            location_status="present",
            status="available",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=user_c,
            location_status="present",
            status="available",
        )

        changed_fields = apply_confirmed_values(self.atm)

        self.atm.refresh_from_db()

        self.assertEqual(self.atm.status, "available")
        self.assertEqual(len(changed_fields), 1)

        self.assertEqual(
            changed_fields[0]["changed_by"],
            user_c,
        )

    def test_user_can_participate_in_multiple_consensus_decisions(self):
        user_c = User.objects.create_user(
            username="report_user_c",
            password="testpass123",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="busy",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_b,
            location_status="present",
            status="busy",
        )

        apply_confirmed_values(self.atm)
        self.atm.refresh_from_db()

        self.assertEqual(self.atm.status, "busy")

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=self.user_a,
            location_status="present",
            status="available",
        )

        ATMReport.objects.create(
            atm=self.atm,
            reported_by=user_c,
            location_status="present",
            status="available",
        )

        apply_confirmed_values(self.atm)
        self.atm.refresh_from_db()

        self.assertEqual(self.atm.status, "available")

        self.assertTrue(
            ATMChangeLog.objects.filter(
                atm=self.atm,
                field="status",
                new_value="available",
                changed_by=user_c,
            ).exists()
        )




class ATMAnonymousSubmissionTest(TestCase):

    def setUp(self):
        self.bank = Bank.objects.create(
            name="Anonymous Test Bank",
            code="ANON_TEST",
        )

        self.url = reverse("add_atm")

    def test_anonymous_user_can_add_atm(self):
        response = self.client.post(
            self.url,
            {
                "bank": self.bank.id,
                "governorate": "Ismailia",
                "city": "Abu Khalifa",
                "address": "Test ATM Address",
                "latitude": "30.5833",
                "longitude": "32.2667",
                "status": "unknown",
            },
        )

        self.assertEqual(
            response.status_code,
            201,
            response.content.decode(),
        )

        self.assertEqual(
            response["Content-Type"],
            "application/json",
        )

        data = response.json()

        self.assertTrue(data["success"])

        atm = ATM.objects.get(pk=data["id"])

        self.assertIsNone(atm.created_by)

        self.assertEqual(
            atm.verification_status,
            "unverified",
        )


class AnonymousATMFeedbackFlowTest(TestCase):

    def setUp(self):
        self.bank = Bank.objects.create(
            name="Feedback Test Bank",
            code="FEEDBACK_TEST",
        )

        self.atm = ATM.objects.create(
            bank=self.bank,
            latitude=30.585458,
            longitude=32.262538,
            status="unknown",
        )

        self.visit_url = reverse(
            "atm-visit-create",
            args=[self.atm.pk],
        )

        self.pending_url = reverse(
            "pending-visit-feedback",
        )

        self.feedback_url = reverse(
            "atm-customer-feedback-create",
            args=[self.atm.pk],
        )

    def create_guest_visit(self, client):

        response = client.post(
            self.visit_url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            201,
            response.content.decode(),
        )

        visit = ATMVisit.objects.get(
            pk=response.data["visit"]["id"]
        )

        return visit

    def make_visit_due(self, visit):

        visit.feedback_due_at = (
            timezone.now() - timedelta(seconds=1)
        )

        visit.save(
            update_fields=["feedback_due_at"]
        )

    def submit_feedback(
        self,
        client,
        visit,
        status_value="available",
    ):

        return client.post(
            self.feedback_url,
            {
                "visit": visit.pk,
                "bank": self.bank.pk,
                "location_status": "present",
                "status": status_value,
            },
            format="json",
        )

    def test_guest_can_register_visit(self):

        client = APIClient()

        visit = self.create_guest_visit(client)

        visitor_id = client.session.get(
            "cashpulse_visitor_id"
        )

        self.assertIsNotNone(visitor_id)

        self.assertIsNone(visit.user_id)

        self.assertEqual(
            str(visit.visitor_id),
            visitor_id,
        )

        self.assertAlmostEqual(
            (visit.feedback_due_at - visit.started_at).total_seconds(),
            600,
            delta=2,
        )

    def test_guest_feedback_appears_only_after_ten_minutes(self):

        client = APIClient()

        visit = self.create_guest_visit(client)

        response = client.get(self.pending_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

        self.make_visit_due(visit)

        response = client.get(self.pending_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

        self.assertEqual(
            response.data[0]["id"],
            visit.pk,
        )

    def test_guest_can_submit_feedback_once(self):

        client = APIClient()

        visit = self.create_guest_visit(client)

        self.make_visit_due(visit)

        response = self.submit_feedback(
            client,
            visit,
        )

        self.assertEqual(
            response.status_code,
            201,
            response.content.decode(),
        )

        feedback = ATMCustomerFeedback.objects.get(
            visit=visit
        )

        self.assertIsNone(feedback.reported_by_id)

        visit.refresh_from_db()

        self.assertEqual(
            visit.status,
            "completed",
        )

        duplicate_response = self.submit_feedback(
            client,
            visit,
        )

        self.assertEqual(
            duplicate_response.status_code,
            400,
        )

    def test_two_different_guests_can_confirm_atm_status(self):

        client_a = APIClient()
        client_b = APIClient()

        visit_a = self.create_guest_visit(client_a)
        visit_b = self.create_guest_visit(client_b)

        self.assertNotEqual(
            visit_a.visitor_id,
            visit_b.visitor_id,
        )

        self.make_visit_due(visit_a)
        self.make_visit_due(visit_b)

        first_response = self.submit_feedback(
            client_a,
            visit_a,
            "available",
        )

        self.assertEqual(
            first_response.status_code,
            201,
            first_response.content.decode(),
        )

        self.atm.refresh_from_db()

        self.assertEqual(
            self.atm.status,
            "unknown",
        )

        second_response = self.submit_feedback(
            client_b,
            visit_b,
            "available",
        )

        self.assertEqual(
            second_response.status_code,
            201,
            second_response.content.decode(),
        )

        self.atm.refresh_from_db()

        self.assertEqual(
            self.atm.status,
            "available",
        )

        self.assertTrue(
            ATMChangeLog.objects.filter(
                atm=self.atm,
                field="status",
                new_value="available",
                change_source="community_consensus",
                changed_by__isnull=True,
            ).exists()
        )

    def test_same_guest_cannot_count_as_two_contributors(self):

        client = APIClient()

        visit_a = self.create_guest_visit(client)
        visit_b = self.create_guest_visit(client)

        self.assertEqual(
            visit_a.visitor_id,
            visit_b.visitor_id,
        )

        self.make_visit_due(visit_a)
        self.make_visit_due(visit_b)

        first_response = self.submit_feedback(
            client,
            visit_a,
            "available",
        )

        self.assertEqual(first_response.status_code, 201)

        second_response = self.submit_feedback(
            client,
            visit_b,
            "available",
        )

        self.assertEqual(second_response.status_code, 201)

        self.atm.refresh_from_db()

        self.assertEqual(
            self.atm.status,
            "unknown",
        )

    def test_due_feedback_blocks_new_visit(self):

            client = APIClient()

            # First visit.
            first_visit = self.create_guest_visit(client)

            # A second visit is allowed before the first is due.
            second_response = client.post(
                self.visit_url,
                {},
                format="json",
            )

            self.assertEqual(second_response.status_code, 201)

            # Make the first visit due.
            self.make_visit_due(first_visit)

            # A third visit must now be blocked.
            blocked_response = client.post(
                self.visit_url,
                {},
                format="json",
            )

            self.assertEqual(
                blocked_response.status_code,
                409,
            )

            self.assertTrue(
                blocked_response.data["pending_feedback"]
            )

            self.assertEqual(
                blocked_response.data["pending_visit_id"],
                first_visit.pk,
            )

            # No third visit should have been created.
            self.assertEqual(
                ATMVisit.objects.filter(
                    visitor_id=first_visit.visitor_id,
                ).count(),
                2,
            )
