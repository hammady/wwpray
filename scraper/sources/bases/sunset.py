from math import acos, asin, cos, degrees, radians, sin


def sunset_utc_seconds(date, latitude, longitude):
    """Seconds since midnight UTC of the sunset on a local date, within about a
    minute, from the sunrise equation. It can exceed 24 hours in the Americas,
    where the sun sets after midnight UTC in summer."""
    # days since noon UTC on 2000-01-01, shifted to local solar noon
    days = date.toordinal() - 730120
    solar_noon = days - longitude / 360
    anomaly = radians((357.5291 + 0.98560028 * solar_noon) % 360)
    center = 1.9148 * sin(anomaly) + 0.02 * sin(2 * anomaly) + 0.0003 * sin(3 * anomaly)
    ecliptic = radians((degrees(anomaly) + center + 282.9372) % 360)
    transit = solar_noon + 0.0053 * sin(anomaly) - 0.0069 * sin(2 * ecliptic)
    declination = asin(sin(ecliptic) * sin(radians(23.44)))
    # -0.833 degrees accounts for refraction and the radius of the sun
    hour_angle = acos(
        (sin(radians(-0.833)) - sin(radians(latitude)) * sin(declination))
        / (cos(radians(latitude)) * cos(declination)))
    return round((transit + degrees(hour_angle) / 360 - days) * 86400 + 43200)
