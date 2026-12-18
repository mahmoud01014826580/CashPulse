
import csv
from pathlib import Path

from django.db import transaction
from django.core.management.base import BaseCommand, CommandError

from atms.models import ATM, Bank


class Command(BaseCommand):
    help = "Import ATM data from a CSV file"

    def add_arguments(self, parser):
        parser.add_argument(
            "csv_file",
            type=str,
            help="Path to the CSV file containing ATM data",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        csv_file = options["csv_file"]
        csv_path = Path(csv_file)

        if not csv_path.exists():
            raise CommandError(
                f"CSV file not found: {csv_path}"
            )

        with csv_path.open(
            mode="r",
            encoding="utf-8-sig",
            newline=""
        ) as file:
            reader = csv.DictReader(file)
            rows = list(reader)

        self.stdout.write(
            self.style.SUCCESS(
                f"Found {len(rows)} rows in CSV."
            )
        )

        created_count = 0
        skipped_count = 0

        for row in rows:
            bank_name = row["bank"].strip()

            try:
                bank = Bank.objects.get(name=bank_name)

            except Bank.DoesNotExist:
                self.stdout.write(
                    self.style.WARNING(
                        f"Bank not found: {bank_name}"
                    )
                )
                skipped_count += 1
                continue

            latitude = row["latitude"].strip() or None
            longitude = row["longitude"].strip() or None

            if ATM.objects.filter(
                bank=bank,
                latitude=latitude,
                longitude=longitude,
            ).exists():
                self.stdout.write(
                    self.style.WARNING(
                        f"Duplicate skipped: {row['address']}"
                    )
                )
                skipped_count += 1
                continue

            ATM.objects.create(
                bank=bank,
                governorate=row["governorate"].strip(),
                address=row["address"].strip(),
                area=row["area"].strip(),
                location_group=row["location_group"].strip(),
                latitude=latitude,
                longitude=longitude,
                withdrawal=  True ,
                deposit=row["deposit"].strip().lower() == "true",
                currency_exchange=(
                    row["currency_exchange"].strip().lower() == "true"
                ),
                status=row["status"].strip(),
                source=row["source"].strip(),
                verification_status=row["verification_status"].strip(),
            )

            created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Created: {created_count}"
            )
        )

        self.stdout.write(
            self.style.WARNING(
                f"Skipped: {skipped_count}"
            )
        )
