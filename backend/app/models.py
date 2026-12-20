from datetime import date, datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, Date, FetchedValue, Index, String, Integer, Float, DateTime, ForeignKey, Text, text as sql_text
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base

def now_utc():
    return datetime.now(timezone.utc)

class Company(Base):
    __tablename__ = "companies"
    # 'company' = a business (sites / departments, several managers); 'individual' = a person with their own vehicles and drivers
    # (no site / department to fill in). Every company that exists before the column was added is 'company'.
    __table_args__ = (CheckConstraint("account_type IN ('company','individual')", name="companies_account_type_check"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    account_type: Mapped[str] = mapped_column(String(12), nullable=False, default="company", server_default=sql_text("'company'"))
    # ISO country code (20 December 2026), set by the Super Admin; its cities are the ones a driver can be in (app/places_logic.py)
    country: Mapped[str] = mapped_column(String(2), nullable=False, default="SA", server_default=sql_text("'SA'"))

class Driver(Base):
    __tablename__ = "drivers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(20), default="active")
    # 'driver', or 'passenger': signs in to the app, rides the buses, never drives and never has a vehicle (app/rider_rules.py)
    kind: Mapped[str] = mapped_column(String(16), default="driver", server_default=sql_text("'driver'"), nullable=False)
    # a city of the company's country (20 December 2026, app/places_logic.py), not tied to a site: one city can hold several sites
    city: Mapped[str | None] = mapped_column(String(40), nullable=True)

class DriverMetadata(Base):
    __tablename__ = 'driver_metadata'
    driver_id: Mapped[int] = mapped_column(ForeignKey('drivers.id'), primary_key=True)
    id_number: Mapped[str] = mapped_column(String(40), nullable=False)
    site_name: Mapped[str] = mapped_column(String(160), nullable=False)

class Vehicle(Base):
    __tablename__ = "vehicles"
    # MC motorcycle, LV light vehicle, MT medium truck, HV heavy truck, BU bus (vehicle_classes.py). Decides which event values (speeding, harsh braking ...) apply to the vehicle.
    # status (December 2026, app/vehicle_status_logic.py): only an Active vehicle can have a driver; every change is in vehicle_status_events
    __table_args__ = (CheckConstraint("vehicle_class IN ('MC','LV','MT','HV','BU')", name="vehicles_vehicle_class_check"),
                      CheckConstraint("status IN ('active','parked','in_workshop','accident')", name="vehicles_status_check"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    plate_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    make_model: Mapped[str] = mapped_column(String(120), default="")
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    door_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    assigned_driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)
    odometer_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    vehicle_class: Mapped[str] = mapped_column(String(2), nullable=False, default="LV", server_default=sql_text("'LV'"))
    # the code on the bus's boarding sticker; made the first time a manager asks for it (features/passenger_accounts.py)
    boarding_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Active / Parked are set by the database by the driver link (trigger vehicles_auto_status, migration 0045): read back after a write
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=sql_text("'active'"), server_onupdate=FetchedValue())
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class VehicleStatusEvent(Base):
    """One change of a vehicle's status ('change'), or a trip driven in a vehicle that was not Active ('driven')."""
    __tablename__ = "vehicle_status_events"
    __table_args__ = (CheckConstraint("kind IN ('change','driven')", name="vehicle_status_events_kind_check"),
                      Index("ix_vehicle_status_events_vehicle", "vehicle_id", "created_at"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    accident_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    driver_id: Mapped[int | None] = mapped_column(Integer, nullable=True)   # the driver removed, or the one who drove
    trip_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

class Trip(Base):
    __tablename__ = "trips"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"), index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    distance_km: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(20), default="active")
    # driver_locations.id of the last point counted into distance_km (app/trip_distance.py); NULL until the first good point
    distance_anchor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # when the phone said the trip had ended while its points were still uploading (POST /mobile/trips/{id}/ended); NULL otherwise
    device_ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # made as a passenger in someone else's car (app/passenger_trips.py): kept with its route, but no odometer, score or report
    is_passenger: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sql_text('false'), nullable=False)
    passenger_set_by: Mapped[str | None] = mapped_column(String(16), nullable=True)
    passenger_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # when the server last received anything for the trip; a trip still uploading is not ended by the system
    last_upload_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # ended by the server: active for more than 24 hours with nothing received for an hour
    system_ended: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sql_text('false'), nullable=False)

class OdometerReading(Base):
    __tablename__ = "odometer_readings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    reading_km: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="MANUAL")
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class MaintenanceSchedule(Base):
    __tablename__ = "maintenance_schedules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    service_type: Mapped[str] = mapped_column(String(32), nullable=False)
    interval_km: Mapped[float] = mapped_column(Float, nullable=False)
    last_service_km: Mapped[float] = mapped_column(Float, nullable=False)
    warning_before_km: Mapped[float] = mapped_column(Float, default=500)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    # service reminders by time as well, for any service (migration 0023, app/service_reminders_logic.py). interval_km 0 = not by distance.
    interval_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_service_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    warning_before_days: Mapped[int] = mapped_column(Integer, default=14, server_default=sql_text('14'), nullable=False)
    custom_name: Mapped[str] = mapped_column(String(60), default='', server_default='', nullable=False)
    program_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    auth_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # the platform owner, above the other Super Admins (app/root_account.py); at most one (unique index uq_users_single_root)
    is_root: Mapped[bool] = mapped_column(default=False, server_default=sql_text('false'), nullable=False)
    # the custom role this user holds (table company_roles, app/access_control.py); empty = everything the account type allows
    custom_role_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # set when an administrator chose the password (a new account, a driver's reset); cleared when the person sets their own
    # (revision 0030). A dashboard account can do nothing else until then (auth.current_user); the driver app asks at sign-in.
    must_change_password: Mapped[bool] = mapped_column(default=False, server_default=sql_text('false'), nullable=False)
    __table_args__ = (Index('uq_users_single_root', 'is_root', unique=True, postgresql_where=sql_text('is_root'), sqlite_where=sql_text('is_root')),)


class DriverDeviceSession(Base):
    """One revocable, server-enforced driver installation per account.

    A device ID is a random app-install identifier, not an IMEI or advertising ID.
    The session ID is a separate cryptographic nonce embedded in signed tokens.
    """
    __tablename__ = "driver_device_sessions"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    device_id: Mapped[str] = mapped_column(String(128), nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    last_login_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class DriverAccount(Base):
    __tablename__ = "driver_accounts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, nullable=False)

class DrivingEvent(Base):
    __tablename__ = "driving_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"), index=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

class DriverLocation(Base):
    __tablename__ = "driver_locations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"), index=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id"), index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy_m: Mapped[float] = mapped_column(Float, nullable=False)
    speed_kmh: Mapped[float] = mapped_column(Float, default=0)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

class CompanyDrivingSettings(Base):
    __tablename__ = "company_driving_settings"
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    speeding_kmh: Mapped[float] = mapped_column(Float, default=100)
    harsh_accel_ms2: Mapped[float] = mapped_column(Float, default=3)
    harsh_brake_ms2: Mapped[float] = mapped_column(Float, default=3)


class CompanyClassThresholds(Base):
    """Event values of one vehicle class (MC, LV, MT, HV, BU) when they differ from the company-wide ones in CompanyDrivingSettings.

    A class without a row follows the company-wide values. Removed together with the company (ON DELETE CASCADE)."""
    __tablename__ = "company_class_thresholds"
    __table_args__ = (CheckConstraint("vehicle_class IN ('MC','LV','MT','HV','BU')", name="company_class_thresholds_class_check"),)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    vehicle_class: Mapped[str] = mapped_column(String(2), primary_key=True)
    speeding_kmh: Mapped[float] = mapped_column(Float, nullable=False)
    harsh_accel_ms2: Mapped[float] = mapped_column(Float, nullable=False)
    harsh_brake_ms2: Mapped[float] = mapped_column(Float, nullable=False)
    aggressive_accel_ms2: Mapped[float] = mapped_column(Float, nullable=False)
    aggressive_brake_ms2: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

class CompanyEventCondition(Base):
    __tablename__ = "company_event_conditions"
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(40), primary_key=True)
    max_gps_age_seconds: Mapped[float] = mapped_column(Float, default=2)
    max_hdop: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_satellites: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_accuracy_m: Mapped[float] = mapped_column(Float, default=50)


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)

class AccountInvitation(Base):
    __tablename__ = "account_invitations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LocationShare(Base):
    """A link that shows one vehicle's live location to anyone who has it (17 December 2026; app/location_share_logic.py).
    Only the hash of the link's secret is kept."""
    __tablename__ = "location_shares"
    __table_args__ = (Index("ix_location_shares_vehicle", "vehicle_id", "created_at"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"))
    secret_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    trip_id: Mapped[int | None] = mapped_column(Integer, nullable=True)        # set when the link lasts until this trip ends
    show_driver: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    show_speed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    note: Mapped[str | None] = mapped_column(String(120), nullable=True)      # who it was sent to, for the manager's list
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    opens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

