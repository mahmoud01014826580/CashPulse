from django.test import TestCase
from django.contrib.auth import get_user_model

from atms.models import ATM, Bank
from django.db import IntegrityError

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
        count = self.atm.add_verification(
            self.user_b
        )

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

        self.assertIsNotNone(
            self.atm.verified_at,
        )
