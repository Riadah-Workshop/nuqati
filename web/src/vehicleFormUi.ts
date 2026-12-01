// Everything the vehicle editor decides, in one place, so the ONE form that adds a vehicle and edits a vehicle cannot drift apart:
// what is blank or filled at the start, what counts as a change, what is refused and in which words, what is sent to the server, and
// which drivers can be chosen. No imports on purpose: web/tests/vehicle_form.test.ts runs it with plain Node.
// The server's side is backend/app/schemas.py (VehicleCreate) and backend/app/features/admin_records.py (the PATCH of a vehicle); a
// contract test (backend/test_vehicle_one_form_contract.py) pins that the fields here are the fields there.

export type Lang = 'en' | 'ar';
export type VehicleClass = 'LV' | 'HV';
export type FormMode = 'create' | 'edit';

/** What the editor knows about an existing vehicle. */
export type VehicleRecord = {
  plate_number: string;
  make_model: string;
  year: number | null;
  door_number: string | null;
  odometer_km: number | null;
  assigned_driver_id?: number | null;
  vehicle_class?: string | null;
};

/** What is in the form's boxes: everything is text until it is sent. */
export type VehicleForm = {
  plate: string;
  model: string;
  year: string;
  door: string;
  vehicleClass: VehicleClass;
  driver: string;
  odometer: string;
  reason: string;
};

/** PATCH /api/v1/vehicles/{id}: only what changed. */
export type VehicleUpdateBody = {
  plate_number?: string;
  make_model?: string;
  year?: number | null;
  door_number?: string | null;
  assigned_driver_id?: number | null;
  vehicle_class?: VehicleClass;
  odometer_correction_km?: number;
  odometer_correction_reason?: string;
};

/** POST /api/v1/vehicles. */
export type VehicleCreateBody = {
  company_id: number;
  plate_number: string;
  make_model: string;
  year: number | null;
  door_number: string | null;
  assigned_driver_id: number | null;
  odometer_km: number | null;
  vehicle_class: VehicleClass;
};

export const MIN_YEAR = 1900;
export const MAX_YEAR = 2100;
export const MIN_REASON_LENGTH = 5;

export function classOf(value: unknown): VehicleClass {
  return value === 'HV' ? 'HV' : 'LV';
}

/** The form for an existing vehicle, or a blank one for a new vehicle (class LV, nothing else filled in). */
export function formFromVehicle(vehicle: VehicleRecord | null): VehicleForm {
  if (!vehicle) return { plate: '', model: '', year: '', door: '', vehicleClass: 'LV', driver: '', odometer: '', reason: '' };
  return {
    plate: vehicle.plate_number,
    model: vehicle.make_model,
    year: vehicle.year === null || vehicle.year === undefined ? '' : String(vehicle.year),
    door: vehicle.door_number || '',
    vehicleClass: classOf(vehicle.vehicle_class),
    driver: vehicle.assigned_driver_id == null ? '' : String(vehicle.assigned_driver_id),
    odometer: vehicle.odometer_km == null ? '' : String(vehicle.odometer_km),
    reason: '',
  };
}

export function parsedYear(form: VehicleForm): number | null {
  return form.year === '' ? null : Number(form.year);
}

export function parsedDriver(form: VehicleForm): number | null {
  return form.driver === '' ? null : Number(form.driver);
}

/** Only a super administrator corrects the odometer of an existing vehicle, and only by typing a different number. */
export function readingChanged(original: VehicleRecord | null, form: VehicleForm, canCorrectOdometer: boolean): boolean {
  if (!original) return false;
  return canCorrectOdometer && form.odometer !== '' && Number(form.odometer) !== original.odometer_km;
}

/** Whether there is anything to save: for an existing vehicle, a difference from the record; for a new one, anything typed or chosen. */
export function formChanged(original: VehicleRecord | null, form: VehicleForm, canCorrectOdometer: boolean): boolean {
  if (!original) {
    return form.plate.trim() !== '' || form.model.trim() !== '' || form.year !== '' || form.door.trim() !== '' || form.driver !== '' ||
      form.odometer !== '' || form.vehicleClass !== 'LV';
  }
  return form.plate.trim() !== original.plate_number || form.model.trim() !== original.make_model || parsedYear(form) !== original.year ||
    (form.door.trim() || null) !== (original.door_number || null) || parsedDriver(form) !== (original.assigned_driver_id ?? null) ||
    form.vehicleClass !== classOf(original.vehicle_class) || readingChanged(original, form, canCorrectOdometer);
}

/** '' when the form can be sent, otherwise what to tell the person (the first problem only). */
export function formProblem(original: VehicleRecord | null, form: VehicleForm, canCorrectOdometer: boolean, lang: Lang): string {
  const ar = lang === 'ar';
  if (!form.plate.trim() || !form.model.trim()) {
    return ar ? 'رقم اللوحة والماركة والموديل حقول مطلوبة.' : 'Plate number and make/model are required.';
  }
  const year = parsedYear(form);
  if (form.year !== '' && (year === null || !Number.isInteger(year) || year < MIN_YEAR || year > MAX_YEAR)) {
    return ar ? 'أدخل سنة موديل صحيحة بين 1900 و2100.' : 'Enter a valid model year (1900–2100).';
  }
  if (!original) {
    if (form.odometer !== '' && (!Number.isFinite(Number(form.odometer)) || Number(form.odometer) < 0)) {
      return ar ? 'أدخل قراءة عداد صحيحة (صفر أو أكثر).' : 'Enter a valid odometer reading (0 or more).';
    }
    return '';
  }
  if (readingChanged(original, form, canCorrectOdometer) &&
      (!Number.isFinite(Number(form.odometer)) || Number(form.odometer) < 0 || form.reason.trim().length < MIN_REASON_LENGTH)) {
    return ar ? 'أدخل قراءة عداد صحيحة وسبب التصحيح بخمسة أحرف على الأقل.' : 'Enter a non-negative odometer and a correction reason (at least 5 characters).';
  }
  return '';
}

/** The PATCH: the fields that differ from the record, and the audited odometer correction when the reading was changed. */
export function updateBody(original: VehicleRecord, form: VehicleForm, canCorrectOdometer: boolean): VehicleUpdateBody {
  const changes: VehicleUpdateBody = {};
  const plate = form.plate.trim();
  const model = form.model.trim();
  const door = form.door.trim() || null;
  const year = parsedYear(form);
  const driver = parsedDriver(form);
  if (plate !== original.plate_number) changes.plate_number = plate;
  if (model !== original.make_model) changes.make_model = model;
  if (year !== original.year) changes.year = year;
  if (door !== (original.door_number || null)) changes.door_number = door;
  if (driver !== (original.assigned_driver_id ?? null)) changes.assigned_driver_id = driver;
  if (form.vehicleClass !== classOf(original.vehicle_class)) changes.vehicle_class = form.vehicleClass;
  if (readingChanged(original, form, canCorrectOdometer)) {
    changes.odometer_correction_km = Number(form.odometer);
    changes.odometer_correction_reason = form.reason.trim();
  }
  return changes;
}

/** The POST for a new vehicle of [companyId]: every field is sent, empty ones as null. */
export function createBody(companyId: number, form: VehicleForm): VehicleCreateBody {
  return {
    company_id: companyId,
    plate_number: form.plate.trim(),
    make_model: form.model.trim(),
    year: parsedYear(form),
    door_number: form.door.trim() || null,
    assigned_driver_id: parsedDriver(form),
    odometer_km: form.odometer === '' ? null : Number(form.odometer),
    vehicle_class: form.vehicleClass,
  };
}

/** The drivers that can be chosen: those of the vehicle's company who have no other vehicle, and the one already assigned. */
export function eligibleDrivers<D extends { id: number; company_id: number }, V extends { id: number; assigned_driver_id?: number | null }>(
  drivers: D[], companyId: number, vehicles: V[], vehicleId: number | null, assignedId: number | null | undefined,
): D[] {
  return drivers.filter((d) => d.company_id === companyId &&
    (d.id === assignedId || !vehicles.some((v) => v.id !== vehicleId && v.assigned_driver_id === d.id)));
}

/** The words that change between adding and editing; the rest of the form reads the same in both. */
export function modeText(mode: FormMode, canEdit: boolean, lang: Lang) {
  const ar = lang === 'ar';
  if (mode === 'create') {
    return {
      aria: ar ? 'إضافة مركبة' : 'Add vehicle',
      kicker: ar ? 'أصول الأسطول · مركبة جديدة' : 'FLEET ASSET · NEW VEHICLE',
      heading: ar ? 'إضافة مركبة' : 'Add a vehicle',
      intro: ar ? 'أدخل بيانات المركبة مرة واحدة، ويمكنك تعديل كل شيء لاحقاً من الصفحة نفسها.' : 'Enter the vehicle once; you can change everything later on this same page.',
      crumb: ar ? 'مركبة جديدة' : 'New vehicle',
      save: ar ? 'إضافة المركبة' : 'Add vehicle',
      saving: ar ? 'جارٍ الإضافة…' : 'Adding…',
      discard: ar ? 'تجاهل هذه المركبة الجديدة؟' : 'Discard this new vehicle?',
      pending: ar ? 'لم تُحفظ بعد' : 'Not saved yet',
      clean: ar ? 'لم يُدخل شيء بعد' : 'Nothing entered yet',
      meterSub: ar ? 'المسافة عند بدء التسجيل' : 'Mileage when the vehicle is registered',
      odometerLabel: ar ? 'قراءة العداد عند التسجيل (كم)' : 'Odometer at registration (km)',
      odometerNote: ar ? 'اختياري. أول قراءة للمركبة، وتُسجَّل القراءات اللاحقة من صفحة العداد.' : 'Optional. The first reading of this vehicle; later readings are recorded on the Odometer page.',
    };
  }
  return {
    aria: ar ? 'تعديل المركبة' : 'Edit vehicle',
    kicker: ar ? 'أصول الأسطول · تفاصيل المركبة' : 'FLEET ASSET · VEHICLE DETAILS',
    heading: canEdit ? (ar ? 'تعديل المركبة' : 'Edit vehicle') : (ar ? 'تفاصيل المركبة' : 'Vehicle details'),
    intro: ar ? 'تعديل جميع حقول المركبة الحالية من صفحة واحدة.' : 'Update all existing vehicle fields in one place.',
    crumb: '',
    save: ar ? 'حفظ جميع التغييرات' : 'Save all changes',
    saving: ar ? 'جارٍ الحفظ…' : 'Saving…',
    discard: ar ? 'تجاهل التغييرات غير المحفوظة على المركبة؟' : 'Discard unsaved vehicle changes?',
    pending: ar ? 'تغييرات غير محفوظة' : 'Unsaved changes',
    clean: ar ? 'البيانات محدثة' : 'All fields are up to date',
    meterSub: ar ? 'المسافة الحالية وتصحيحات المدير الموثقة' : 'Current mileage and audited administrator corrections',
    odometerLabel: ar ? 'قراءة العداد الحالية (كم)' : 'Current odometer (km)',
    odometerNote: '',
  };
}
