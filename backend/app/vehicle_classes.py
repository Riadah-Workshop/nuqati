"""The vehicle classes, in one place (the owner, 2026-12-09: "all five, include the bus").

    MC  motorcycle     delivery bikes and scooters
    LV  light vehicle  cars, SUVs, pickups and vans up to 3.5 t
    MT  medium truck   3.5 to 12 t: box trucks, small tippers
    HV  heavy truck    above 12 t: tractor heads, trailers, tankers
    BU  bus            minibuses and coaches

LV and HV are the two classes Nuqati started with; every vehicle that existed keeps its class. The weights are the bands of the Saudi
periodic inspection (under 3.5 t, 3.5 to 12 t, above 12 t). The class decides which event values judge the vehicle when its class has
its own (event_rules_logic.py), and a service program can be for one class. No database needed here.
"""

VEHICLE_CLASSES = ('MC', 'LV', 'MT', 'HV', 'BU')
DEFAULT_VEHICLE_CLASS = 'LV'
CLASS_NAMES = {'MC': 'Motorcycle', 'LV': 'Light vehicle', 'MT': 'Medium truck', 'HV': 'Heavy truck', 'BU': 'Bus'}


def is_vehicle_class(value) -> bool:
    return value in VEHICLE_CLASSES
