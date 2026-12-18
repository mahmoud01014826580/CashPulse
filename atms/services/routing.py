from math import radians, sin, cos, sqrt, atan2


def find_nearest_atm(atms, user_lat, user_lon):
    nearest_atm = None
    shortest_distance = float("inf")

    for atm in atms:
        lat1 = radians(user_lat)
        lon1 = radians(user_lon)

        lat2 = radians(atm.latitude)
        lon2 = radians(atm.longitude)

        dlat = lat2 - lat1
        dlon = lon2 - lon1

        a = (
            sin(dlat / 2) ** 2
            + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
        )

        c = 2 * atan2(sqrt(a), sqrt(1 - a))

        distance = 6371 * c

        if distance < shortest_distance:
            shortest_distance = distance
            nearest_atm = atm

    return nearest_atm