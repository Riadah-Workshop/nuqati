"""The assignment board: which driver holds which vehicle, changed by dropping a driver on a vehicle's line. The pure rules.

One driver per vehicle and one vehicle per driver. A change is a short list of links, each "this vehicle gets this driver" (or
nobody). A driver named in a link leaves any other vehicle he held. Nothing here touches the database, so it is tested without one
(test_assignment_board_logic.py); the routes are in features/assignment_board.py.
"""

MAX_LINKS = 2          # a drop is one link; a swap is two
MIN_REASON = 12        # the same as the handover's administrative release


def plan(links, holder_of) -> dict:
    """What a list of links changes.

    `links`: [(vehicle_id, driver_id or None), ...]. `holder_of`: {vehicle_id: driver_id or None} for every vehicle of the company.
    Returns {'problem': str} or {'changes': [(vehicle_id, from_driver, to_driver)], 'displaced': [driver_id], 'replaced': [driver_id]}.
    `displaced`: drivers who held a vehicle and hold none afterwards. `replaced`: those of them pushed out by another driver
    taking their vehicle (the caller asks the manager to confirm these).
    """
    links = list(links or [])
    if not 1 <= len(links) <= MAX_LINKS:
        return {'problem': f'Send one or {MAX_LINKS} links'}
    vehicles = [vehicle for vehicle, _ in links]
    drivers = [driver for _, driver in links if driver is not None]
    if len(set(vehicles)) != len(vehicles):
        return {'problem': 'A vehicle is named twice'}
    if len(set(drivers)) != len(drivers):
        return {'problem': 'A driver is named twice'}
    if any(vehicle not in holder_of for vehicle in vehicles):
        return {'problem': 'Vehicle not found in this company'}
    after = dict(holder_of)
    for vehicle, holder in holder_of.items():
        if holder is not None and holder in drivers and vehicle not in vehicles:
            after[vehicle] = None                    # a driver named in a link leaves the vehicle he held
    for vehicle, driver in links:
        after[vehicle] = driver
    changes = [(vehicle, holder_of[vehicle], after[vehicle]) for vehicle in sorted(holder_of) if holder_of[vehicle] != after[vehicle]]
    holding = {driver for driver in after.values() if driver is not None}
    displaced = sorted({before for _, before, _ in changes if before is not None and before not in holding})
    replaced = sorted({holder_of[vehicle] for vehicle, driver in links
                       if driver is not None and holder_of[vehicle] not in (None, driver) and holder_of[vehicle] not in holding})
    return {'changes': changes, 'displaced': displaced, 'replaced': replaced}


def affected_drivers(changes) -> list:
    """Every driver who gains, loses or changes a vehicle."""
    return sorted({driver for _, before, after in changes for driver in (before, after) if driver is not None})


def reason_problem(reason) -> str:
    """Why a written reason is not enough ('' when it is). Asked only when a handover made in the app is being overridden."""
    text = ' '.join(str(reason or '').split())
    return '' if len(text) >= MIN_REASON else f'Write why the handover is being overridden ({MIN_REASON} characters or more)'
