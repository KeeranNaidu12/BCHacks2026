"""Turn a household's address into a map point (latitude, longitude).

Uses the BC Address Geocoder (https://geocoder.api.gov.bc.ca), the province's free
address service: no API key needed. Set GEOCODER=none to switch it off (tests, offline demos).

Geocoding never blocks a sign-up. If the service is down or the address can't be
matched precisely, the household is saved without a location and simply isn't on the map.
"""
import json
import logging
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import current_app

log = logging.getLogger(__name__)

BC_GEOCODER_URL = "https://geocoder.api.gov.bc.ca/addresses.json"
TIMEOUT_SECONDS = 5
MIN_SCORE = 70
# Only house- or block-level matches. A street, town or province match would put the
# pin far from the real home, which is worse than no pin.
PRECISE_MATCHES = {"CIVIC_NUMBER", "BLOCK"}


def geocode(address: str) -> tuple[float, float] | None:
    """Return (lat, lng) for an address, or None if it can't be placed precisely."""
    provider = current_app.config.get("GEOCODER", "bc")
    if provider == "none" or not address.strip():
        return None
    if provider != "bc":
        raise ValueError(f"Unknown GEOCODER {provider!r}. Use 'bc' or 'none'.")
    try:
        return _parse_bc_response(_fetch_bc(address))
    except Exception:  # network error, timeout, bad JSON: save the household without a pin
        log.warning("Geocoding failed", exc_info=True)
        return None


def _fetch_bc(address: str) -> dict:
    query = urlencode({"addressString": address, "maxResults": 1, "outputSRS": 4326})
    request = Request(f"{BC_GEOCODER_URL}?{query}", headers={"Accept": "application/json"})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 (fixed https URL)
        return json.load(response)


def _parse_bc_response(data: dict) -> tuple[float, float] | None:
    features = data.get("features") or []
    if not features:
        return None
    properties = features[0].get("properties", {})
    if properties.get("score", 0) < MIN_SCORE or properties.get("matchPrecision") not in PRECISE_MATCHES:
        return None
    lng, lat = features[0]["geometry"]["coordinates"]  # GeoJSON order is longitude, latitude
    return lat, lng
