"""Nuqati API entry point: `uvicorn app.main:app`.

This module only assembles the application. Each feature module in `app/features/` registers its own
routes on the shared `app` when imported, so the IMPORT ORDER BELOW IS THE ROUTE REGISTRATION ORDER and
also the order in which startup SQL runs. Do not reorder without checking `docs/ARCHITECTURE.md`.
"""
from .api_app import app  # noqa: F401  (created and configured first)

from .features import mobile_audit  # noqa: F401  (driver-app evidence: privacy, lifecycle, heartbeat, notifications, safety observations)
from .features import health  # noqa: F401  (/health and /ready)
from .features import vehicle_status_routes  # noqa: F401  (vehicle status: Active, Parked, In workshop, Accident, Inactive)
from .features import location_shares  # noqa: F401  (share a vehicle's live location with a link)
from .features import document_scan  # noqa: F401  (scan a document to fill its number and expiry day)
from .features import in_vehicle_alerts  # noqa: F401  (buzzer and spoken alerts on the phone, 19 December 2026)
from .features import truck_bans  # noqa: F401  (truck ban times and alerts, 20 December 2026)
from .features import places  # noqa: F401  (company country and driver city, 20 December 2026)
from .features import truck_ban_watch  # noqa: F401  (truck ban reminders and Muroor watcher, 20 December 2026)
from .features import change_log_view  # noqa: F401  (the change log: what changed and who changed it)
from .features import history_map  # noqa: F401  (Historical Tracking on a map: violation hotspots and "who was here?")
from .features import auth_accounts  # noqa: F401  (login, password reset, e-mail change, driver login)
from .features import mfa_accounts  # noqa: F401  (two-step sign-in: second step, enrolment, recovery codes, reset)
from .features import directory  # noqa: F401  (users, companies, drivers, vehicles, odometer)
from .features import maintenance  # noqa: F401  (maintenance, vehicle care, smart oil)
from .features import admin_records  # noqa: F401  (edit/delete records, company logo on edit)
from .features import driver_accounts  # noqa: F401  (driver accounts, /mobile/me, company logo, branding)
from .features import fleet_settings  # noqa: F401  (thresholds, severity, event policy)
from .features import geofence_zones  # noqa: F401  (geofence zones and geometry)
from .features import scoring  # noqa: F401  (Safety Score, RAG policy, phase 4 risk)
from .features import driving_policy  # noqa: F401  (geofence crossings, driving policy, event conditions)
from .features import trips  # noqa: F401  (trip lifecycle, GPS samples, safety events)
from .features import invitations  # noqa: F401  (user invitations)
from .features import branding  # noqa: F401  (branding and labels)
from .features import monthly_reports  # noqa: F401  (monthly reports and export)
from .features import assistance  # noqa: F401  (roadside/workshop assistance)
from .features import fleet_overview  # noqa: F401  (fleet overview summaries)

# Optional second-source vehicle hardware telemetry (read-only to trip/odometer data).
from .hardware import router as hardware_router
app.include_router(hardware_router)


# Scheduled, company-scoped email report subscriptions.
from .report_subscriptions import install_report_subscriptions
install_report_subscriptions(app)
from .features import vehicle_trips  # noqa: F401  (the vehicle's own trips, from its tracker)
from .features import vehicle_videos  # noqa: F401  (Video Gallery and Live Video: the dashcam's video, under its vehicle)
from .features import live_tracking  # noqa: F401  (live snapshot, position requests)
from .features import diagnostics  # noqa: F401  (driver-app diagnostics)


# Standalone additive, internet-only vehicle handover module.
from .vehicle_handover import router as handover_router
app.include_router(handover_router)


# Persistent, company-scoped manager alerts for unreachable driver devices.
# The alert is based on missed authenticated heartbeats, not inferred VPN status.
from .connectivity_alerts import install_connection_monitor
install_connection_monitor(app)
from .features import access_roles  # noqa: F401  (custom roles: a level per page for a company's user)
from .features import overview_insights  # noqa: F401  (the Overview's "needs attention" strip and safety picture)
from .features import service_reminders  # noqa: F401  (reminders by distance or time for any service, and service programs)
from .features import event_rules  # noqa: F401  (event rules at three levels: company, group of vehicles, one vehicle)
from .features import fleet_documents  # noqa: F401  (vehicle and driver documents with expiry days)
from .features import vehicle_cleaning  # noqa: F401  (daily cleaning photos, kept 72 hours)
from .features import impersonation  # noqa: F401  (a Super Admin signs in as a company's user, recorded)
from .features import passenger_accounts  # noqa: F401  (passenger accounts: boarding, attendance sheet, SOS)
from .features import connection_alerts  # noqa: F401  (unreachable-driver alerts)
from .features import security_audit_log  # noqa: F401  (read access to the security audit trail)
from .features import account_export  # noqa: F401  (a copy of one's own data, "Download my data")
from .features import announcements  # noqa: F401  (manager messages to drivers and the driver inbox)
from .features import recognition  # noqa: F401  (monthly driver recognition: ranking, awards, honour roll)
from .features import recognition_challenges  # noqa: F401  (challenges, live leaderboard, badges, cleanest vehicle)
from .features import app_errors  # noqa: F401  (errors the two apps report, and support's list of them)
from .features import company_features  # noqa: F401  (which parts of the driver app each company uses)
from .features import wallet_card  # noqa: F401  (the driver's Apple Wallet card)
from .features import wallet_card_setup  # noqa: F401  (setting the card up from the dashboard)
from .features import assignment_board  # noqa: F401  (the Assignment board page: drop a driver on a vehicle's line)
from .features import google_wallet  # noqa: F401  (the driver's card in Google Wallet, and its setup)
from .features import driving_hours  # noqa: F401  (driving hours: checks per company, the page, the app line)
from .features import journeys  # noqa: F401  (journey management: request, risk assessment, approval)
from .features import crash_checks  # noqa: F401  (crash detection: what the phones found, and the alert when nobody answers)
from .features import road_speed  # noqa: F401  (speeding by the road's own limit: road data, results, reviews)
from .features import vehicle_checks  # noqa: F401  (is the driver in the right vehicle: trips started away from it, two phones on one)
from .features import wallet_card_scan  # noqa: F401  (the card's QR code, and what a company shows on its cards)
from .features import service_records  # noqa: F401  (battery and tyre invoices with warranty, vehicle service history)
from .features import photos  # noqa: F401  (the photo of a driver and of a vehicle, added from the dashboard)
from .features import billing  # noqa: F401  (subscriptions: the switch, the trial, the price per vehicle, invoices)
from .features import push  # noqa: F401  (iPhone notifications: the registered phones, the test button, sending when a message is sent)

# Already imported above, so these lines do not change the registration order.
from .features.fleet_settings import speed_limits_for_trips, thresholds
from .features.scoring import calculate_safety_score, flexible_rag_policy, score_policy

# Additive reference-inspired daily reports (other reports are unchanged).
from .concept_reports import register_concept_reports
register_concept_reports(app,score_policy=score_policy,flexible_rag_policy=flexible_rag_policy,
                         calculate_safety_score=calculate_safety_score,thresholds=thresholds,speed_limits=speed_limits_for_trips)
