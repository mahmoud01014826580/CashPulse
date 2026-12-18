
from math import radians, sin, cos, sqrt, atan2

from atms.models import ATM


osm_atms = [
    ("14202190955", 30.1415327, 31.3418511),
    ("14202190957", 30.1415571, 31.3422909),
    ("14202196183", 30.1415664, 31.3423298),
    ("14214179159", 30.1415032, 31.3312796),
    ("14214206051", 30.1414733, 31.3312253),
    ("14214253293", 30.1415184, 31.3335235),
    ("14214261013", 30.1418652, 31.3359402),
    ("14421918368", 30.1414578, 31.3331384),
]


def calculate_distance(lat1, lon1, lat2, lon2):
    earth_radius = 6371000

    lat1, lon1, lat2, lon2 = map(
        radians,
        [lat1, lon1, lat2, lon2],
    )

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        sin(dlat / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    )

    return 2 * earth_radius * atan2(
        sqrt(a),
        sqrt(1 - a),
    )


existing_atms = ATM.objects.exclude(
    latitude__isnull=True
).exclude(
    longitude__isnull=True
).select_related("bank")


for osm_id, lat, lon in osm_atms:
    print(f"\nOSM ID: {osm_id}")

    matches = []

    for atm in existing_atms:
        distance = calculate_distance(
            lat,
            lon,
            atm.latitude,
            atm.longitude,
        )

        if distance <= 100:
            matches.append((distance, atm))

    if matches:
        for distance, atm in sorted(matches, key=lambda item: item[0]):
            print(
                f"ATM ID: {atm.id} | "
                f"Bank: {atm.bank} | "
                f"Distance: {distance:.1f} m | "
                f"Source: {atm.source}"
            )
    else:
        print("No existing ATM within 100 meters.")
