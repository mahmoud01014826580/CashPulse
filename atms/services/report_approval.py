from django.db.models import Q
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


def get_report_contributor_identity(report):

    if report.reported_by_id is not None:
        return ("user", report.reported_by_id)

    if isinstance(report, ATMCustomerFeedback):
        if report.visit_id and report.visit.visitor_id:
            return ("visitor", str(report.visit.visitor_id))

    return None



def get_valid_reports(atm, field_name):
    config = REPORT_FIELDS[field_name]
    reports = []

    for report_model, report_field in config["report_fields"].items():
        queryset = report_model.objects.filter(
            atm=atm,
            location_status="present",
            **{f"{report_field}__isnull": False},
        )

        if report_model is ATMReport:
            queryset = queryset.filter(
                reported_by__isnull=False
            )
        else:
            queryset = queryset.filter(
                Q(reported_by__isnull=False)
                | Q(visit__visitor_id__isnull=False)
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

    # Keep only the latest report from each contributor.
    latest_by_contributor = {}

    for report in reports:
        identity = get_report_contributor_identity(report)

        if identity is not None:
            latest_by_contributor[identity] = report

    unique_reports = sorted(
        latest_by_contributor.values(),
        key=lambda report: (report.created_at, report.pk),
    )

    if len(unique_reports) < 2:
        return None, None

    first_report = unique_reports[-2]
    second_report = unique_reports[-1]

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
