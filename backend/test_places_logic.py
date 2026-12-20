"""Countries, cities and sites (app/places_logic.py)."""
import pytest

from app import places_logic as places


def test_a_site_is_checked():
    site = places.clean_site({'name': '  Riyadh   depot ', 'country': 'sa', 'city': 'riyadh'})
    assert site == {'name': 'Riyadh depot', 'country': 'SA', 'city': 'riyadh', 'timezone': 'Asia/Riyadh'}
    assert places.clean_site({'name': 'Dubai hub', 'country': 'AE'})['timezone'] == 'Asia/Dubai'
    for bad in ({'name': 'x', 'country': 'SA'}, {'name': 'Depot', 'country': 'XX'}, {'name': 'Depot', 'country': 'SA', 'city': 'dubai'},
                {'name': 'Depot', 'country': 'SA', 'timezone': 'not a zone'}):
        with pytest.raises(places.PlaceError):
            places.clean_site(bad)


def test_old_site_names_are_placed_in_a_city():
    assert places.guess_city('Riyadh depot') == 'riyadh'
    assert places.guess_city('فرع جدة') == 'jeddah'
    assert places.guess_city('Head office') is None


def test_ban_rules_name_their_cities():
    assert places.rule_cities({'group': 'eastern'}) == ['dammam', 'khobar', 'dhahran']
    assert places.rule_cities({'group': 'riyadh-roads'}) == ['riyadh']
    assert places.rule_cities({'group': 'my-site', 'cities': ['jeddah', 'nowhere']}) == ['jeddah']
    assert places.rule_cities({'group': 'my-site'}) == []


def test_the_catalog_is_consistent():
    data = places.catalog()
    codes = {c['code'] for c in data['countries']}
    assert all(city['country'] in codes for city in data['cities'])
    assert all(city in places.CITIES for cities in places.BAN_GROUP_CITIES.values() for city in cities)
