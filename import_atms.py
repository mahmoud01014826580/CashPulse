import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

import pandas as pd
from django.db import transaction

from atms.models import ATM, Bank


FILE_PATH = r"F:\projects\CashPulse\ismailia_town_atms.xlsx"



BANK_CODES = {
    "Banque Misr": "BANQUE_MISR",
    "National Bank of Egypt": "NBE",
    "CIB": "CIB",
    "Banque Du Caire": "BDC",
    "EG Bank": "EG_BANK",
    "IDB": "IDB",
}



def to_bool(value):
    return str(value).strip().lower() == "yes"


df = pd.read_excel(FILE_PATH)

print(f"Found {len(df)} ATM records in Excel.")


with transaction.atomic():

    imported = 0

    for _, row in df.iterrows():

        bank_name = str(row["bank_name"]).strip()
        

        bank, created = Bank.objects.get_or_create(
            name=bank_name,
            defaults={
                "code": BANK_CODES.get(
                    bank_name,
                    bank_name.upper().replace(" ", "_")
                )
            }
        )

        ATM.objects.create(
            bank=bank,
            address=str(row["address"]).strip(),
            area=str(row["area"]).strip(),
            withdrawal= True,
            deposit=to_bool(row["deposit"]),
            source=str(row["source"]).strip(),
        )

        imported += 1


print(f"Imported {imported} ATMs successfully.")