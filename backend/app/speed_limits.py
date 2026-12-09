"""The speeding limit that applies to each trip.

Each vehicle class (motorcycle, light vehicle, medium truck, heavy truck, bus) can have its own limit, so a report that scores many trips needs the limit of each trip,
not one number. Nothing here touches the database or the web framework, so the scoring, the reports and the unit tests can all use it.
"""


class SpeedLimits(float):
    """The company-wide limit as a plain number, plus the limit of each trip whose vehicle class has its own value.

    Code that needs one number keeps working (this is a float). Code that knows the trip asks `speed_limit_of`.
    """

    def __new__(cls, company_limit, by_trip=None):
        value = super().__new__(cls, company_limit)
        value.by_trip = dict(by_trip or {})
        return value


def speed_limit_of(limit, trip_id):
    """The limit for one trip: its own value when there is one, otherwise the plain number."""
    by_trip = getattr(limit, "by_trip", None)
    if by_trip and trip_id in by_trip:
        return by_trip[trip_id]
    return float(limit)
