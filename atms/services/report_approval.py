
from django.db import transaction

from atms.models import ATM, ATMReport, ATMCustomerFeedback


REPORT_FIELDS = {
    "status": {
        "atm_field": "status",
        "report_fields": {
            ATMReport: "status",
            ATMCustomerFeedback: "status",
        },
        "ignored_values": {"unknown", ""},
    },
    "withdrawal": {
        "atm_field": "withdrawal",
        "report_fields": {
            ATMReport: "withdrawal_available",
            ATMCustomerFeedback: "withdrawal_available",
        },
        "ignored_values": {None},
    },
    "deposit": {
        "atm_field": "deposit",
        "report_fields": {
            ATMReport: "deposit_available",
            ATMCustomerFeedback: "deposit_available",
        },
        "ignored_values": {None},
    },
    "currency_exchange": {
        "atm_field": "currency_exchange",
        "report_fields": {
            ATMReport: "currency_exchange_available",
            ATMCustomerFeedback: "currency_exchange_available",
        },
        "ignored_values": {None},
    },
}


def get_valid_reports(atm, field_name):
    config = REPORT_FIELDS[field_name]
    reports = []

    for report_model, report_field in config["report_fields"].items():
        queryset = report_model.objects.filter(
            atm=atm,
            location_status="present",
            reported_by__isnull=False,
            **{f"{report_field}__isnull": False},
        )

        ignored_values = config["ignored_values"] - {None}

        if ignored_values:
            queryset = queryset.exclude(
                **{f"{report_field}__in": ignored_values}
            )

        reports.extend(queryset)

    reports.sort(
        key=lambda report: (report.created_at, report.pk)
    )

    return reports


def get_confirmed_value(atm, field_name):
    reports = get_valid_reports(atm, field_name)

    if len(reports) < 2:
        return None, None

    first_report = reports[-2]
    second_report = reports[-1]

    if first_report.reported_by_id == second_report.reported_by_id:
        return None, None

    config = REPORT_FIELDS[field_name]

    first_field = config["report_fields"][type(first_report)]
    second_field = config["report_fields"][type(second_report)]

    first_value = getattr(first_report, first_field)
    second_value = getattr(second_report, second_field)

    if first_value != second_value:
        return None, None

    return second_value, second_report


@transaction.atomic
def apply_confirmed_values(atm):
    atm = ATM.objects.select_for_update().get(pk=atm.pk)

    changed_fields = []

    for field_name, config in REPORT_FIELDS.items():
        confirmed_value, confirming_report = get_confirmed_value(
            atm,
            field_name,
        )

        if confirming_report is None:
            continue

        atm_field = config["atm_field"]
        current_value = getattr(atm, atm_field)

        if current_value == confirmed_value:
            continue

        setattr(atm, atm_field, confirmed_value)

        atm.save(
            update_fields=[atm_field],
            changed_by=confirming_report.reported_by,
            change_source="community_consensus",
        )

        changed_fields.append(
            {
                "field": atm_field,
                "old_value": current_value,
                "new_value": confirmed_value,
                "changed_by": confirming_report.reported_by,
            }
        )

    return changed_fields
