
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from openpyxl import load_workbook

from atms.models import ATM, Bank


class Command(BaseCommand):

    help = "Import Banque Misr ATMs in Sharqia from Excel"

    def add_arguments(self, parser):

        mode = parser.add_mutually_exclusive_group(
            required=True
        )

        mode.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview import without saving data",
        )

        mode.add_argument(
            "--confirm",
            action="store_true",
            help="Import validated ATM records",
        )

        parser.add_argument(
            "--file",
            default=str(
                Path(settings.BASE_DIR)
                / "data"
                / "CashPulse_BanqueMisr_Sharqia_Import.xlsx"
            ),
            help="Excel file path",
        )

    def parse_bool(self, value):

        if value is None or value == "":
            return False

        if isinstance(value, bool):
            return value

        if value in (1, 1.0):
            return True

        if value in (0, 0.0):
            return False

        value = str(value).strip().lower()

        if value in ("true", "1", "yes"):
            return True

        if value in ("false", "0", "no"):
            return False

        raise ValueError(
            f"Invalid service value: {value}"
        )

    def coordinate_key(self, latitude, longitude):
        return (
            round(latitude, 5),
            round(longitude, 5),
        )

    def handle(self, *args, **options):

        excel_path = Path(options["file"])

        if not excel_path.exists():
            raise CommandError(
                f"Excel file not found: {excel_path}"
            )

        try:
            workbook = load_workbook(
                excel_path,
                read_only=True,
                data_only=True,
            )
        except Exception as exc:
            raise CommandError(
                f"Could not read Excel file: {exc}"
            )

        if "Import_ready" not in workbook.sheetnames:
            workbook.close()
            raise CommandError(
                "Import_ready sheet was not found."
            )

        sheet = workbook["Import_ready"]

        headers = [
            cell.value
            for cell in next(sheet.iter_rows(
                min_row=1,
                max_row=1,
            ))
        ]

        required_columns = {
            "bank",
            "governorate",
            "address",
            "latitude",
            "longitude",
            "withdrawal",
            "deposit",
            "currency_exchange",
        }

        missing = required_columns - set(headers)

        if missing:
            workbook.close()
            raise CommandError(
                f"Missing columns: {', '.join(sorted(missing))}"
            )

        column_index = {
            name: headers.index(name)
            for name in required_columns
        }

        try:
            bank = Bank.objects.get(
                code="BANQUE_MISR"
            )
        except Bank.DoesNotExist:
            workbook.close()
            raise CommandError(
                "Banque Misr was not found in database."
            )
        except Bank.MultipleObjectsReturned:
            workbook.close()
            raise CommandError(
                "Multiple banks found with BANQUE_MISR code."
            )

        existing_keys = {
            self.coordinate_key(lat, lon)
            for lat, lon in ATM.objects.filter(
                bank=bank,
                governorate="Sharqia",
                latitude__isnull=False,
                longitude__isnull=False,
            ).values_list("latitude", "longitude")
        }

        seen_keys = set()
        import_rows = []
        errors = []
        duplicate_count = 0

        for excel_row, values in enumerate(
            sheet.iter_rows(
                min_row=2,
                values_only=True,
            ),
            start=2,
        ):

            if not any(value is not None for value in values):
                continue

            try:
                row = {
                    name: values[index]
                    for name, index in column_index.items()
                }

                if str(row["bank"]).strip() != "Banque Misr":
                    raise ValueError(
                        "Unexpected bank name."
                    )

                if str(row["governorate"]).strip() != "Sharqia":
                    raise ValueError(
                        "Unexpected governorate."
                    )

                address = str(
                    row["address"] or ""
                ).strip()

                if not address:
                    raise ValueError(
                        "Address is empty."
                    )

                latitude = float(row["latitude"])
                longitude = float(row["longitude"])

                if not (-90 <= latitude <= 90):
                    raise ValueError("Invalid latitude.")

                if not (-180 <= longitude <= 180):
                    raise ValueError("Invalid longitude.")

                key = self.coordinate_key(
                    latitude,
                    longitude,
                )

                if key in existing_keys or key in seen_keys:
                    duplicate_count += 1
                    continue

                atm_data = {
                    "bank": bank,
                    "governorate": "Sharqia",
                    "address": address,
                    "latitude": latitude,
                    "longitude": longitude,
                    "withdrawal": True,
                    "deposit": self.parse_bool(
                        row["deposit"]
                    ),
                    "currency_exchange": self.parse_bool(
                        row["currency_exchange"]
                    ),
                    "status": "unknown",
                    "verification_status": "unverified",
                    "source": "Banque Misr",
                }

                import_rows.append(atm_data)
                seen_keys.add(key)

            except (ValueError, TypeError, IndexError) as exc:
                errors.append(
                    f"Excel row {excel_row}: {exc}"
                )

        workbook.close()

        self.stdout.write("\n--- IMPORT PREVIEW ---")

        self.stdout.write(
            f"Bank: {bank.name}"
        )

        self.stdout.write(
            "Governorate: Sharqia"
        )

        self.stdout.write(
            f"Ready to import: {len(import_rows)}"
        )

        self.stdout.write(
            f"Duplicates skipped: {duplicate_count}"
        )

        self.stdout.write(
            f"Invalid rows: {len(errors)}"
        )

        if errors:
            for error in errors:
                self.stdout.write(
                    self.style.ERROR(error)
                )

        if options["dry_run"]:

            self.stdout.write(
                self.style.WARNING(
                    "\nDRY RUN: No database changes were made."
                )
            )
            return

        if errors:
            raise CommandError(
                "Import cancelled because invalid rows exist."
            )

        created_count = 0
        skipped_count = 0

        with transaction.atomic():

            current_keys = {
                self.coordinate_key(lat, lon)
                for lat, lon in ATM.objects.filter(
                    bank=bank,
                    governorate="Sharqia",
                    latitude__isnull=False,
                    longitude__isnull=False,
                ).values_list("latitude", "longitude")
            }

            for atm_data in import_rows:

                key = self.coordinate_key(
                    atm_data["latitude"],
                    atm_data["longitude"],
                )

                if key in current_keys:
                    skipped_count += 1
                    continue

                ATM.objects.create(**atm_data)

                current_keys.add(key)
                created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"\nSuccessfully created: {created_count}"
            )
        )

        self.stdout.write(
            self.style.WARNING(
                f"Skipped during confirmation: {skipped_count}"
            )
        )
