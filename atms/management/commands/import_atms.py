import csv
import math
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from atms.models import ATM, Bank


GOVERNORATE_MAP = {
    "Cairo": "Cairo",
    "Alexandria": "Alexandria",
    "Port Said": "Port Said",
    "El Suez": "Suez",
    "Damietta": "Damietta",
    "Dakahlia": "Dakahlia",
    "El Sharqeya": "Sharqia",
    "Qalyubia": "Qalyubia",
    "Kafr El Shaikh": "Kafr El Sheikh",
    "Gharbya": "Gharbia",
    "Monufia": "Monufia",
    "Beheira": "Beheira",
    "Ismaileya": "Ismailia",
    "Giza": "Giza",
    "Bani Suef": "Beni Suef",
    "Fayoum": "Fayoum",
    "Minya": "Minya",
    "Assyout": "Assiut",
    "Sohag": "Sohag",
    "Qena": "Qena",
    "Luxor": "Luxor",
    "Aswan": "Aswan",
    "Red Sea": "Red Sea",
    "Wadi El Gadid": "New Valley",
    "Marsa Matrouh": "Matrouh",
    "North Sinai": "North Sinai",
    "South Sinai": "South Sinai",
}

VALID_GOVERNORATES = {
    value for value, label in ATM._meta.get_field("governorate").choices
}


def clean(value):
    if value is None:
        return ""
    return str(value).strip()


def parse_bool(value):
    """
    Convert yes/no or true/false to True/False.
    Empty values remain None.
    """
    value = clean(value).lower()

    if value in ("yes", "true", "1"):
        return True

    if value in ("no", "false", "0"):
        return False

    if value == "":
        return None

    raise ValueError(f"Unrecognized boolean value: {value}")


def parse_coordinate(value):
    if value is None or clean(value) == "":
        return None

    number = float(value)

    if not math.isfinite(number):
        raise ValueError("Coordinate is not a finite number.")

    return number


class Command(BaseCommand):
    help = "Import ATM data from CSV or Excel files safely."

    def add_arguments(self, parser):
        parser.add_argument(
            "file_path",
            type=str,
            help="Path to the CSV or XLSX file.",
        )

        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview the import without saving anything.",
        )

    def read_excel(self, file_path):
        try:
            from openpyxl import load_workbook
        except ImportError:
            raise CommandError(
                "openpyxl is required to read Excel files."
            )

        workbook = load_workbook(
            file_path,
            read_only=True,
            data_only=True,
        )

        try:
            worksheet = workbook.active
            rows = worksheet.iter_rows(values_only=True)

            headers = next(rows, None)

            if not headers:
                raise CommandError("The Excel file is empty.")

            headers = [
                clean(header).lower()
                for header in headers
            ]

            required_headers = {
                "governorate",
                "name",
                "address",
                "lat",
                "lng",
                "withdrawal",
                "deposit",
                "currency_exchange",
            }

            missing = required_headers - set(headers)

            if missing:
                raise CommandError(
                    f"Missing Excel columns: {', '.join(sorted(missing))}"
                )

            result = []

            for values in rows:
                if not any(value is not None for value in values):
                    continue

                result.append(dict(zip(headers, values)))

            return result

        finally:
            workbook.close()

    def read_csv(self, file_path):
        with file_path.open(
            mode="r",
            encoding="utf-8-sig",
            newline="",
        ) as file:
            reader = csv.DictReader(file)

            if not reader.fieldnames:
                raise CommandError("The CSV file is empty.")

            return [
                {
                    clean(key).lower(): value
                    for key, value in row.items()
                }
                for row in reader
                if any(clean(value) for value in row.values())
            ]

    def handle(self, *args, **options):
        file_path = Path(options["file_path"])
        dry_run = options["dry_run"]

        if not file_path.exists():
            raise CommandError(f"File not found: {file_path}")

        extension = file_path.suffix.lower()

        if extension == ".xlsx":
            rows = self.read_excel(file_path)
            is_nbe_excel = True

        elif extension == ".csv":
            rows = self.read_csv(file_path)
            is_nbe_excel = False

        else:
            raise CommandError(
                "Unsupported file type. Use .xlsx or .csv."
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Found {len(rows)} non-empty rows."
            )
        )

        if is_nbe_excel:
            try:
                nbe_bank = Bank.objects.get(code="NBE")
            except Bank.DoesNotExist:
                raise CommandError(
                    "National Bank of Egypt (NBE) was not found."
                )
            except Bank.MultipleObjectsReturned:
                raise CommandError(
                    "More than one bank has code NBE. Import cancelled."
                )

        created_count = 0
        skipped_count = 0
        reasons = Counter()

        existing_coordinates = {}

        def skip(reason, message=None):
            nonlocal skipped_count

            skipped_count += 1
            reasons[reason] += 1

            if message:
                self.stdout.write(
                    self.style.WARNING(message)
                )

        # Dry Run never enters a database-writing transaction.
        transaction_context = (
            nullcontext() if dry_run else transaction.atomic()
        )

        with transaction_context:
            for row_number, row in enumerate(rows, start=2):
                try:
                    if is_nbe_excel:
                        bank = nbe_bank
                        governorate_source = clean(row.get("governorate"))
                        governorate = GOVERNORATE_MAP.get(
                            governorate_source,
                            governorate_source,
                        )

                        address = clean(row.get("address"))
                        area = clean(row.get("name"))

                        latitude = parse_coordinate(row.get("lat"))
                        longitude = parse_coordinate(row.get("lng"))

                        withdrawal = True
                        deposit = parse_bool(row.get("deposit"))
                        currency_exchange = parse_bool(
                            row.get("currency_exchange")
                        )

                        location_group = ""
                        status = "unknown"
                        source = "NBE Excel import"
                        verification_status = "unverified"

                    else:
                        bank_name = clean(row.get("bank"))

                        if not bank_name:
                            skip("missing_bank")
                            continue

                        try:
                            bank = Bank.objects.get(name=bank_name)
                        except Bank.DoesNotExist:
                            skip(
                                "bank_not_found",
                                f"Row {row_number}: Bank not found: {bank_name}",
                            )
                            continue
                        except Bank.MultipleObjectsReturned:
                            skip(
                                "ambiguous_bank",
                                f"Row {row_number}: Multiple banks named {bank_name}",
                            )
                            continue

                        governorate = clean(row.get("governorate"))
                        address = clean(row.get("address"))
                        area = clean(row.get("area"))
                        location_group = clean(
                            row.get("location_group")
                        )

                        latitude = parse_coordinate(
                            row.get("latitude")
                        )
                        longitude = parse_coordinate(
                            row.get("longitude")
                        )
                        withdrawal =True
                        deposit = parse_bool(row.get("deposit"))
                        currency_exchange = parse_bool(
                            row.get("currency_exchange")
                        )

                        status = clean(row.get("status")) or "unknown"
                        source = clean(row.get("source")) or "CSV import"
                        verification_status = (
                            clean(row.get("verification_status"))
                            or "unverified"
                        )

                    if not governorate:
                        skip("missing_governorate")
                        continue

                    if governorate not in VALID_GOVERNORATES:
                        skip(
                            "invalid_governorate",
                            f"Row {row_number}: Unknown governorate: {governorate}",
                        )
                        continue

                    if latitude is None or longitude is None:
                        skip("missing_coordinates")
                        continue

                    if not (-90 <= latitude <= 90):
                        skip("invalid_latitude")
                        continue

                    if not (-180 <= longitude <= 180):
                        skip("invalid_longitude")
                        continue

                    if not address:
                        skip("missing_address")
                        continue

                    if len(address) > 200:
                        skip(
                            "address_too_long",
                            f"Row {row_number}: Address exceeds 200 characters.",
                        )
                        continue

                    if len(area) > 100:
                        skip(
                            "area_too_long",
                            f"Row {row_number}: Branch name exceeds 100 characters.",
                        )
                        continue

                    coordinate = (latitude, longitude)

                    if bank.pk not in existing_coordinates:
                        existing_coordinates[bank.pk] = set(
                            ATM.objects.filter(
                                bank=bank,
                                latitude__isnull=False,
                                longitude__isnull=False,
                            ).values_list("latitude", "longitude")
                        )

                    if coordinate in existing_coordinates[bank.pk]:
                        skip("duplicate_coordinates")
                        continue

                    # Also prevents exact duplicates within the same file.
                    existing_coordinates[bank.pk].add(coordinate)

                    if not dry_run:
                        ATM.objects.create(
                            bank=bank,
                            governorate=governorate,
                            address=address,
                            area=area,
                            location_group=location_group,
                            latitude=latitude,
                            longitude=longitude,
                            withdrawal=withdrawal,
                            deposit=deposit,
                            currency_exchange=currency_exchange,
                            status=status,
                            source=source,
                            verification_status=verification_status,
                        )

                    created_count += 1

                except (ValueError, TypeError, IndexError) as error:
                    skip(
                        "invalid_data",
                        f"Row {row_number}: {error}",
                    )

        title = "DRY RUN RESULTS" if dry_run else "IMPORT RESULTS"

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS(f"--- {title} ---"))
        self.stdout.write(f"Rows read: {len(rows)}")
        self.stdout.write(f"Would create / Created: {created_count}")
        self.stdout.write(f"Skipped: {skipped_count}")

        if reasons:
            self.stdout.write("")
            self.stdout.write("Skip reasons:")

            for reason, count in sorted(reasons.items()):
                self.stdout.write(f"  {reason}: {count}")

        if dry_run:
            self.stdout.write("")
            self.stdout.write(
                self.style.WARNING(
                    "Dry Run only: no database records were created or changed."
                )
            )
        else:
            self.stdout.write("")
            self.stdout.write(
                self.style.SUCCESS("Import completed.")
            )