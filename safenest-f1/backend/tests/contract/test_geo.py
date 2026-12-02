"""Address lookup for the home data sheet (/geo/search, /geo/reverse). No network: Photon is replaced."""
import pytest

from app.routers import geo

API = "/api/v1"

PHOTON_STREET = {"properties": {"type": "street", "name": "Story Road", "city": "San Jose", "state": "California",
                                "postcode": "95122"}, "geometry": {"coordinates": [-121.8416678, 37.3407945]}}
PHOTON_HOUSE = {"properties": {"type": "house", "housenumber": "1210", "street": "Story Road", "name": "Bánh Mì Oven",
                               "city": "San Jose", "state": "California", "postcode": "95122"},
                "geometry": {"coordinates": [-121.852, 37.333]}}


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(geo, "GEOCODER_URL", "off")


@pytest.fixture
def photon(monkeypatch):
    calls = []

    async def fake(path, params):
        calls.append((path, params))
        return [PHOTON_HOUSE] if path == "/reverse" else [PHOTON_STREET]
    monkeypatch.setattr(geo, "_photon", fake)
    return calls


def test_search_keeps_the_typed_number_when_osm_has_only_the_street(client, staff, photon):
    r = client.get(f"{API}/geo/search", params={"q": "500 Story Rd"}, headers=staff)
    assert r.status_code == 200
    it = r.json()["items"][0]
    assert it["addressLine"] == "500 Story Road" and it["city"] == "San Jose" and it["state"] == "CA"
    assert it["zip"] == "95122" and it["exact"] is False and it["lat"] == pytest.approx(37.340795)
    assert all(p["bbox"] == geo.BBOX for _, p in photon)          # limited to the South Bay


def test_reverse_returns_the_street_address_not_the_shop_name(client, staff, photon):
    it = client.get(f"{API}/geo/reverse", params={"lat": 37.333, "lng": -121.852}, headers=staff).json()["item"]
    assert it["addressLine"] == "1210 Story Road" and it["zip"] == "95122" and it["exact"] is True
    assert it["lat"] == 37.333 and it["lng"] == -121.852                # the pin stays where it was dropped


def test_offline_falls_back_to_the_known_streets(client, owner, offline):
    items = client.get(f"{API}/geo/search", params={"q": "120 s 10th"}, headers=owner).json()["items"]
    assert items and items[0]["addressLine"] == "120 S 10th St" and items[0]["state"] == "CA"
    it = client.get(f"{API}/geo/reverse", params={"lat": 37.3361, "lng": -121.88}, headers=owner).json()["item"]
    assert it["addressLine"] == "S 10th St"


def test_needs_a_login_and_three_letters(client, staff, offline):
    assert client.get(f"{API}/geo/search", params={"q": "500 Story"}).status_code == 401
    assert client.get(f"{API}/geo/search", params={"q": "ab"}, headers=staff).status_code == 400
