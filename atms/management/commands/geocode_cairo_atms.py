import csv
import time

import requests

from django.core.management.base import BaseCommand
from atms.models import ATM


class Command(BaseCommand):

    def handle(self, *args, **options):

        atms = ATM.objects.filter(
            governorate="cairo",
            latitude__isnull=True,
            longitude__isnull=True,
        ).select_related("bank")

        output_file = "cairo_geocoded_atms.csv"

        with open(
            output_file,
            "w",
            newline="",
            encoding="utf-8",
        ) as file:

            writer = csv.writer(file)

            writer.writerow([
                "atm_id",
                "bank",
                "address",
                "area",
                "latitude",
                "longitude",
                "display_name",
            ])

            for atm in atms:

                query = (
                    f"{atm.address}, "
                    f"{atm.area}, "
                    f"Cairo, Egypt"
                )

                self.stdout.write(
                    f"Searching ATM {atm.id}: {query}"
                )

                response = requests.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={
                        "q": query,
                        "format": "json",
                        "limit": 1,
                    },
                    headers={
                        "User-Agent": "CashPulse/1.0"
                    },
                    timeout=10,
                )

                if response.status_code != 200:
                    self.stdout.write(
                        self.style.ERROR(
                            f"Failed: HTTP {response.status_code}"
                        )
                    )

                    time.sleep(1)
                    continue

                results = response.json()

                if results:

                    result = results[0]

                    writer.writerow([
                        atm.id,
                        atm.bank.name,
                        atm.address,
                        atm.area,
                        result["lat"],
                        result["lon"],
                        result["display_name"],
                    ])

                    self.stdout.write(
                        self.style.SUCCESS(
                            f"Found: {result['lat']}, "
                            f"{result['lon']}"
                        )
                    )

                else:

                    writer.writerow([
                        atm.id,
                        atm.bank.name,
                        atm.address,
                        atm.area,
                        "",
                        "",
                        "",
                    ])

                    self.stdout.write(
                        self.style.WARNING(
                            "No result found."
                        )
                    )

                file.flush()

                time.sleep(1)

        self.stdout.write(
            self.style.SUCCESS(
                f"Finished. Results saved to {output_file}"
            )
        )