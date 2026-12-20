"""A driver's city is changed inside the driver's page and saved with it; the drivers list shows it (20 December 2026, the owner).
A company admin opens the page too, but changes only the city: the rest is locked and the save sends only the city."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web' / 'src'
APP = (WEB / 'App.tsx').read_text(encoding='utf-8')
PAGE = (WEB / 'DriverEditPage.tsx').read_text(encoding='utf-8')


def test_the_city_is_a_section_of_the_driver_page():
    assert 'id="nq-driver-city"' in PAGE and "set('city',e.target.value)" in PAGE
    assert PAGE.count('<fieldset className="nq-ve-locked" disabled={cityOnly}>') == 2, 'personal details, vehicle and status are locked for a company admin'


def test_the_list_shows_the_city_and_the_save_sends_it():
    assert "<td>{companyPlace?.cities.find(c=>c.code===d.city)?.[lang==='en'?'en':'ar']||'—'}</td>" in APP
    assert 'nq-city-select' not in APP, 'no list in the table any more'
    assert "if(me?.role!=='super_admin'){if(changes.city!==undefined)await request(`/api/v1/drivers/${editingDriver}/city`" in APP
    assert "cityOnly={me.role!=='super_admin'}" in APP
