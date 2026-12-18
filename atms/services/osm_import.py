import json

from django.db import transaction
from django.utils import timezone

from atms.models import (
    ATM,
    ATMImportBatch,
    ATMImportRecord,
    Bank,
)



def load_geojson_features(uploaded_file):
    """
    Read either GeoJSON FeatureCollection or Overpass JSON.
    Convert Overpass elements into GeoJSON Point features.
    """

    try:
        uploaded_file.seek(0)

        data = json.loads(
            uploaded_file.read().decode("utf-8-sig")
        )

    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Invalid JSON file.") from error

    if not isinstance(data, dict):
        raise ValueError("File must contain a JSON object.")

    # Standard GeoJSON
    if data.get("type") == "FeatureCollection":

        features = data.get("features")

        if not isinstance(features, list) or not features:
            raise ValueError("GeoJSON contains no features.")

        return features

    # Overpass JSON
    if "elements" in data:

        elements = data.get("elements")

        if not isinstance(elements, list) or not elements:
            raise ValueError("Overpass file contains no elements.")

        features = []

        for element in elements:

            if not isinstance(element, dict):
                continue

            osm_type = element.get("type")
            osm_id = element.get("id")
            tags = element.get("tags", {})

            if not osm_type or osm_id is None:
                continue

            if not isinstance(tags, dict):
                continue

            # Nodes have direct coordinates.
            if osm_type == "node":
                latitude = element.get("lat")
                longitude = element.get("lon")

            # Ways and relations use their returned center.
            else:
                center = element.get("center", {})

                latitude = center.get("lat")
                longitude = center.get("lon")

            if latitude is None or longitude is None:
                continue

            properties = dict(tags)

            properties["@id"] = f"{osm_type}/{osm_id}"

            features.append({
                "type": "Feature",
                "id": f"{osm_type}/{osm_id}",
                "properties": properties,
                "geometry": {
                    "type": "Point",
                    "coordinates": [
                        float(longitude),
                        float(latitude),
                    ],
                },
            })

        if not features:
            raise ValueError(
                "No valid elements with coordinates were found."
            )

        return features

    raise ValueError(
        "File must be a GeoJSON FeatureCollection "
        "or an Overpass JSON response."
    )



def get_feature_type(feature):
    """
    Identify whether an OSM feature is an ATM
    or a bank branch containing an ATM.
    """

    if not isinstance(feature, dict):
        return None

    properties = feature.get("properties", {})

    if not isinstance(properties, dict):
        return None

    amenity = properties.get("amenity")
    atm = properties.get("atm")

    if amenity == "atm":
        return "atm"

    if amenity == "bank" and atm == "yes":
        return "bank_branch"

    return None


def extract_feature_data(feature):
    """
    Extract OSM identity and geographic coordinates.
    Supports standard Overpass GeoJSON IDs.
    """

    if not isinstance(feature, dict):
        raise ValueError("Invalid GeoJSON feature.")

    properties = feature.get("properties", {})
    geometry = feature.get("geometry", {})

    if not isinstance(properties, dict):
        raise ValueError("Invalid feature properties.")

    # 1. Try the explicit OSM fields first
    osm_type = properties.get("osm_type")
    osm_id = properties.get("osm_id")

    # 2. Fall back to @id or Feature id
    if not osm_type or not osm_id:

        osm_reference = (
            properties.get("@id")
            or feature.get("id")
        )

        if isinstance(osm_reference, str) and "/" in osm_reference:

            osm_type, osm_id = osm_reference.split("/", 1)

    # 3. Validate OSM identity
    valid_types = ("node", "way", "relation")

    if (
        osm_type not in valid_types
        or osm_id is None
        or not str(osm_id).isdigit()
    ):
        raise ValueError("OSM type or ID is missing or invalid.")

    # 4. Validate geometry
    if not isinstance(geometry, dict):
        raise ValueError("Invalid geometry.")

    if geometry.get("type") != "Point":
        raise ValueError("Unsupported geometry type.")

    coordinates = geometry.get("coordinates", [])

    if not isinstance(coordinates, list) or len(coordinates) < 2:
        raise ValueError("Invalid coordinates.")

    longitude, latitude = coordinates[:2]

    if not isinstance(latitude, (int, float)):
        raise ValueError("Invalid latitude.")

    if not isinstance(longitude, (int, float)):
        raise ValueError("Invalid longitude.")

    if not (-90 <= latitude <= 90):
        raise ValueError("Latitude is out of range.")

    if not (-180 <= longitude <= 180):
        raise ValueError("Longitude is out of range.")

    return {
        "osm_type": str(osm_type),
        "osm_id": str(osm_id),
        "latitude": latitude,
        "longitude": longitude,
        "properties": properties,
    }


def get_bank_labels(properties):
    """
    Extract possible bank names from OSM tags.
    Supports both default and Arabic localized labels.
    """

    labels = []

    for field in (
        "brand",
        "brand:ar",
        "operator",
        "operator:ar",
        "name",
        "name:ar",
    ):
        value = properties.get(field)

        if not isinstance(value, str):
            continue

        value = value.strip()

        if value and value not in labels:
            labels.append(value)

    return labels


BANK_ALIASES = {

        # Banque Misr
    "bank misr": "BANQUE_MISR",
    "banque de egypte": "BANQUE_MISR",

    # Ahli United Bank
    "ahli united": "AUB",
    "ahli united bank": "AUB",
    "ahli united": "AUB",
    # Al Baraka
    "albarakah": "ALBARAKA",
    "al baraka": "ALBARAKA",
    "al baraka bank": "ALBARAKA",

    # Arab African International Bank
    "arab african international bank": "AAIB",
    "aaib": "AAIB",

    # CIB
    "commercial international bank": "CIB",
    "cib": "CIB",
    "البنك التجاري الدولي": "CIB" ,
    "سي أي بي" : "CIB",
    "سى اى بى" : "CIB",
    "سي آي بي" : "CIB",

    # QNB
    "qnb al ahli": "QNB",
    "qnb alahli": "QNB",
    "qnb": "QNB",
    "البنك الأهلي القطري": "QNB",
    "البنك الاهلي القطري": "QNB",

    # National Bank of Egypt
    "national bank of egypt": "NBE",
    "nbe": "NBE",
    "البنك الأهلي المصري": "NBE",
    "البنك الاهلي المصري": "NBE",
    "al-ahli bank": "NBE",

    # ADIB
    "adib": "ADIB",
    "abu dhabi islamic bank": "ADIB",

    # Attijariwafa
    "attijariwafa bank": "ATTIJARIWAFA",
    "attijariwafa bank egypt": "ATTIJARIWAFA",

    # QNB
    "البنك الاهلي القطرى": "QNB",
    "qnb al ahly": "QNB",


    # Egyptian Arab Land Bank
    "ealb": "EALB",
    "egyptian arab land bank": "EALB",
    "egyptian arab land bank atm": "EALB",
    "البنك العقاري المصري العربي": "EALB",
    "البنك العقارى المصرى العربى": "EALB",
    "البنك العقاري العربي المصري": "EALB",


    # National Bank of Egypt
    "البنك الأهلي": "NBE",
    "البنك الاهلي": "NBE",

    # CIB
    "البنك التجارى الدولى (سى إى بى cib)": "CIB",
    "cib bank": "CIB",

    # ADIB
    "abu dhabi islamic bank adib": "ADIB",

    # Credit Agricole
    "crédit agricole": "CA",
    "credit agricole": "CA",

    # Banque Misr
    "بنك مصر": "BANQUE_MISR",
}


def find_matching_bank(properties):
    """
    Match an OSM bank label using aliases or exact database names.
    """

    labels = get_bank_labels(properties)

    banks = list(Bank.objects.all())

    for label in labels:

        normalized_label = " ".join(
            label.casefold().split()
        )

        # Check known aliases first
        bank_code = BANK_ALIASES.get(normalized_label)

        if bank_code:
            matching_bank = next(
                (
                    bank for bank in banks
                    if bank.code == bank_code
                ),
                None,
            )

            if matching_bank:
                return matching_bank

        # Fall back to exact bank name or code
        for bank in banks:

            bank_name = " ".join(
                bank.name.casefold().split()
            )

            bank_code = " ".join(
                bank.code.casefold().split()
            )

            if normalized_label in (bank_name, bank_code):
                return bank

    return None


def get_feature_address(properties):
    """
    Extract the available address from OSM properties.
    """

    full_address = properties.get("addr:full")

    if isinstance(full_address, str) and full_address.strip():
        return full_address.strip()

    street = properties.get("addr:street", "")
    house_number = properties.get("addr:housenumber", "")

    address_parts = [
        str(part).strip()
        for part in (street, house_number)
        if part and str(part).strip()
    ]

    return ", ".join(address_parts)


def build_import_record_data(feature):
    """
    Build the data needed to create an ATM import record.
    """

    feature_type = get_feature_type(feature)

    if feature_type is None:
        return None

    extracted_data = extract_feature_data(feature)

    properties = extracted_data["properties"]

    withdrawal = True

    deposit = (
        True
        if properties.get("cash_in") == "yes"
        else None
    )

    currency_exchange = None

    return {
        "osm_type": extracted_data["osm_type"],
        "osm_id": extracted_data["osm_id"],
        "feature_type": feature_type,
        "bank": find_matching_bank(properties),
        "address": get_feature_address(properties),
        "latitude": extracted_data["latitude"],
        "longitude": extracted_data["longitude"],
        "withdrawal": withdrawal,
        "deposit": deposit,
        "currency_exchange": currency_exchange,
        "raw_data": feature,
    }


@transaction.atomic
def create_import_records(batch):
    """
    Parse a batch GeoJSON file and create temporary review records.
    """

    with batch.uploaded_file.open("rb") as uploaded_file:
        features = load_geojson_features(uploaded_file)

    created_count = 0
    skipped_count = 0
    ignored_count = 0

    seen_keys = set()

    # OSM elements already imported in other batches
    imported_keys = set(
        ATMImportRecord.objects.filter(
            review_status="imported"
        )
        .exclude(batch=batch)
        .values_list("osm_type", "osm_id")
    )

    # Records already created for this batch
    existing_keys = set(
        ATMImportRecord.objects.filter(
            batch=batch
        ).values_list("osm_type", "osm_id")
    )

    for feature in features:

        feature_type = get_feature_type(feature)

        if feature_type is None:
            ignored_count += 1
            continue

        record_data = build_import_record_data(feature)

        osm_key = (
            record_data["osm_type"],
            record_data["osm_id"],
        )

        if (
            osm_key in imported_keys
            or osm_key in existing_keys
            or osm_key in seen_keys
        ):
            skipped_count += 1
            continue

        ATMImportRecord.objects.create(
            batch=batch,
            **record_data,
        )

        seen_keys.add(osm_key)
        created_count += 1

    batch.status = "reviewing"
    batch.save(update_fields=["status"])

    return {
        "created": created_count,
        "skipped": skipped_count,
        "ignored": ignored_count,
    }


@transaction.atomic
def approve_import_records(batch_id, selected_ids):

    batch = ATMImportBatch.objects.select_for_update().get(
        pk=batch_id
    )

    records = list(
        batch.records.select_for_update()
        .filter(
            pk__in=selected_ids,
            review_status="pending",
        )
        .select_related("bank")
    )

    if not records:
        return {
            "processed": 0,
            "created": 0,
            "reused": 0,
        }

    unknown_bank = Bank.objects.filter(
        name__iexact="Unknown Bank"
    ).first()

    if unknown_bank is None:

        code = "UNKNOWN"
        counter = 1

        while Bank.objects.filter(code=code).exists():
            code = f"UNKNOWN_{counter}"
            counter += 1

        unknown_bank = Bank.objects.create(
            name="Unknown Bank",
            code=code,
        )

    created_count = 0
    reused_count = 0

    for record in records:

        osm_source = (
            f"OpenStreetMap "
            f"{record.osm_type}/{record.osm_id}"
        )

        previous_record = (
            ATMImportRecord.objects
            .select_for_update()
            .filter(
                osm_type=record.osm_type,
                osm_id=record.osm_id,
                review_status="imported",
            )
            .exclude(pk=record.pk)
            .select_related("atm")
            .first()
        )

        existing_atm = (
            previous_record.atm
            if previous_record and previous_record.atm_id
            else ATM.objects.filter(
                source=osm_source
            ).first()
        )

        if existing_atm:

            record.atm = existing_atm
            reused_count += 1

        else:

            atm = ATM.objects.create(
                bank=record.bank or unknown_bank,
                address=record.address,
                area=batch.area_name,
                governorate=batch.governorate,
                latitude=record.latitude,
                longitude=record.longitude,
                withdrawal=True,
                deposit=None,
                currency_exchange=None,
                status="unknown",
                source=osm_source,
                created_by=batch.created_by,
                verification_status="unverified",
            )

            record.atm = atm
            created_count += 1

        record.review_status = "imported"

        record.save(
            update_fields=[
                "atm",
                "review_status",
            ]
        )

    processed_count = len(records)

    batch.imported_count += processed_count
    batch.reviewed_at = timezone.now()

    has_pending_records = batch.records.filter(
        review_status="pending"
    ).exists()

    if has_pending_records:
        batch.status = "reviewing"
    else:
        batch.status = "imported"
        batch.imported_at = timezone.now()

    batch.save(
        update_fields=[
            "imported_count",
            "reviewed_at",
            "imported_at",
            "status",
        ]
    )

    return {
        "processed": processed_count,
        "created": created_count,
        "reused": reused_count,
    }


@transaction.atomic
def refresh_import_record_banks(batch):
    """
    Recheck bank matching for existing import records.
    """

    records = ATMImportRecord.objects.filter(
        batch=batch
    )

    updated_count = 0
    unmatched_count = 0

    for record in records:

        properties = record.raw_data.get("properties", {})

        matched_bank = find_matching_bank(properties)

        if matched_bank is None:
            unmatched_count += 1
            continue

        if record.bank_id != matched_bank.id:
            record.bank = matched_bank
            record.save(update_fields=["bank"])
            updated_count += 1

    return {
        "updated": updated_count,
        "unmatched": unmatched_count,
    }

