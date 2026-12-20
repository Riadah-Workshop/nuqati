"""Countries and cities (20 December 2026, the owner: to sell outside Saudi Arabia, and to show each company only the truck bans of
the cities where it works). The pattern of the big fleet platforms: the company has a country (its default time zone and units), and
drivers and vehicles belong to sites (depots, branches), each in a country and a city with its own time zone. Groups stay free.

Codes: countries are ISO 3166-1 alpha-2; cities are short lower-case codes; time zones are IANA names. Tested in test_places_logic.py."""
import re

COUNTRIES = {  # code: (English, Arabic, default time zone, speed unit)
    'SA': ('Saudi Arabia', 'المملكة العربية السعودية', 'Asia/Riyadh', 'kmh'),
    'AE': ('United Arab Emirates', 'الإمارات العربية المتحدة', 'Asia/Dubai', 'kmh'),
    'KW': ('Kuwait', 'الكويت', 'Asia/Kuwait', 'kmh'),
    'QA': ('Qatar', 'قطر', 'Asia/Qatar', 'kmh'),
    'BH': ('Bahrain', 'البحرين', 'Asia/Bahrain', 'kmh'),
    'OM': ('Oman', 'عُمان', 'Asia/Muscat', 'kmh'),
    'EG': ('Egypt', 'مصر', 'Africa/Cairo', 'kmh'),
    'JO': ('Jordan', 'الأردن', 'Asia/Amman', 'kmh'),
}

CITIES = {  # code: (country, English, Arabic)
    'riyadh': ('SA', 'Riyadh', 'الرياض'), 'jeddah': ('SA', 'Jeddah', 'جدة'), 'makkah': ('SA', 'Makkah', 'مكة المكرمة'),
    'madinah': ('SA', 'Madinah', 'المدينة المنورة'), 'dammam': ('SA', 'Dammam', 'الدمام'), 'khobar': ('SA', 'Khobar', 'الخبر'),
    'dhahran': ('SA', 'Dhahran', 'الظهران'), 'jubail': ('SA', 'Jubail', 'الجبيل'), 'al-ahsa': ('SA', 'Al-Ahsa', 'الأحساء'),
    'taif': ('SA', 'Taif', 'الطائف'), 'tabuk': ('SA', 'Tabuk', 'تبوك'), 'abha': ('SA', 'Abha', 'أبها'),
    'khamis-mushait': ('SA', 'Khamis Mushait', 'خميس مشيط'), 'buraidah': ('SA', 'Buraidah', 'بريدة'), 'hail': ('SA', 'Hail', 'حائل'),
    'jazan': ('SA', 'Jazan', 'جازان'), 'najran': ('SA', 'Najran', 'نجران'), 'yanbu': ('SA', 'Yanbu', 'ينبع'),
    'dubai': ('AE', 'Dubai', 'دبي'), 'abu-dhabi': ('AE', 'Abu Dhabi', 'أبوظبي'), 'sharjah': ('AE', 'Sharjah', 'الشارقة'),
    'kuwait-city': ('KW', 'Kuwait City', 'مدينة الكويت'), 'doha': ('QA', 'Doha', 'الدوحة'), 'manama': ('BH', 'Manama', 'المنامة'),
    'muscat': ('OM', 'Muscat', 'مسقط'), 'cairo': ('EG', 'Cairo', 'القاهرة'), 'alexandria': ('EG', 'Alexandria', 'الإسكندرية'),
    'amman': ('JO', 'Amman', 'عمّان'),
}

# the cities each truck ban group of the national rules covers (truck_bans_logic.national_rules)
BAN_GROUP_CITIES = {'riyadh': ['riyadh'], 'riyadh-roads': ['riyadh'], 'jeddah': ['jeddah'], 'eastern': ['dammam', 'khobar', 'dhahran']}

NAME_MAX = 120


class PlaceError(ValueError):
    pass


def country_ok(code) -> bool:
    return code in COUNTRIES


def city_ok(city, country=None) -> bool:
    return city in CITIES and (country is None or CITIES[city][0] == country)


def default_timezone(country) -> str:
    return COUNTRIES.get(country, COUNTRIES['SA'])[2]


def clean_site(raw) -> dict:
    """A site as saved: name, country, city (a known code or none), time zone (the country's unless given)."""
    if not isinstance(raw, dict):
        raise PlaceError('A site is required')
    name = ' '.join(str(raw.get('name') or '').split())
    if not 2 <= len(name) <= NAME_MAX:
        raise PlaceError('Site name: 2 to 120 letters')
    country = str(raw.get('country') or '').upper()
    if not country_ok(country):
        raise PlaceError('Choose a country')
    city = raw.get('city') or None
    if city is not None and not city_ok(city, country):
        raise PlaceError('Choose a city of that country')
    timezone = raw.get('timezone') or default_timezone(country)
    if not isinstance(timezone, str) or not re.fullmatch(r'[A-Za-z_]+(/[A-Za-z_+\-0-9]+){1,2}', timezone):
        raise PlaceError('Time zone must be like Asia/Riyadh')
    return {'name': name, 'country': country, 'city': city, 'timezone': timezone}


_GUESS = [('riyadh', ('riyadh', 'riyad', 'الرياض')), ('jeddah', ('jeddah', 'jidda', 'جدة', 'جده')), ('makkah', ('makkah', 'mecca', 'مكة')),
          ('madinah', ('madinah', 'medina', 'المدينة')), ('dammam', ('dammam', 'الدمام')), ('khobar', ('khobar', 'الخبر')),
          ('dhahran', ('dhahran', 'الظهران')), ('jubail', ('jubail', 'الجبيل')), ('al-ahsa', ('ahsa', 'hofuf', 'الأحساء', 'الاحساء')),
          ('taif', ('taif', 'الطائف')), ('tabuk', ('tabuk', 'تبوك')), ('abha', ('abha', 'أبها', 'ابها')), ('buraidah', ('buraid', 'بريدة')),
          ('hail', ('hail', 'حائل')), ('jazan', ('jazan', 'jizan', 'جازان')), ('najran', ('najran', 'نجران')), ('yanbu', ('yanbu', 'ينبع'))]


def guess_city(site_name: str):
    """A Saudi city named in an old free-text site ("Riyadh depot", "فرع جدة"), or None."""
    low = (site_name or '').lower()
    for code, words in _GUESS:
        if any(w in low for w in words):
            return code
    return None


def rule_cities(rule: dict) -> list:
    """The cities a truck ban rule covers: its own list, else what its group covers."""
    own = rule.get('cities')
    if isinstance(own, list) and own:
        return [c for c in own if c in CITIES]
    return list(BAN_GROUP_CITIES.get(rule.get('group'), []))


def catalog() -> dict:
    return {'countries': [{'code': c, 'en': v[0], 'ar': v[1], 'timezone': v[2], 'speed_unit': v[3]} for c, v in COUNTRIES.items()],
            'cities': [{'code': c, 'country': v[0], 'en': v[1], 'ar': v[2]} for c, v in CITIES.items()]}
