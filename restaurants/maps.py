"""Read restaurant details out of a Google Maps link, without a Google API key.

A link shared from the Google Maps app (for example in WhatsApp) is usually a
short link such as ``https://maps.app.goo.gl/AbC123``. Following its redirect
gives a long Google Maps URL that carries the place name and, most of the time,
its coordinates. OpenStreetMap's Nominatim service then turns the coordinates
(or the address text) into a street address and a city.

Google can change its URL format at any time. Everything here is best effort:
whatever can't be read is left blank for you to fill in by hand.
"""

import re
import threading
import time
from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from urllib.parse import parse_qs, unquote_plus, urljoin, urlsplit

import requests
from django.conf import settings

SHORT_LINK_HOSTS = {"maps.app.goo.gl", "goo.gl", "g.co"}
MAX_REDIRECTS = 6

NOMINATIM_URL = "https://nominatim.openstreetmap.org"

# Matches the links we care about inside free text such as a WhatsApp export.
LINK_RE = re.compile(
    r"""https?://
        (?:
            maps\.app\.goo\.gl/\S+
          | goo\.gl/maps/\S+
          | g\.co/kgs/\S+
          | (?:www\.|maps\.)?google\.[a-z.]{2,6}/maps\S*
          | maps\.google\.[a-z.]{2,6}/\S*
        )""",
    re.IGNORECASE | re.VERBOSE,
)
TRAILING_PUNCTUATION = ".,;:!?)]}>\"'"

PLACE_COORDS_RE = re.compile(r"!3d(-?\d{1,3}\.\d+)!4d(-?\d{1,3}\.\d+)")
VIEWPORT_COORDS_RE = re.compile(r"@(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)")
PLAIN_COORDS_RE = re.compile(r"^\s*(-?\d{1,3}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)\s*$")
OG_TITLE_RE = re.compile(r'<meta[^>]+(?:property|itemprop)="(?:og:title|name)"[^>]+content="([^"]*)"', re.I)


class MapsLookupError(Exception):
    """The link could not be read. The message is safe to show to the user."""


@dataclass
class PlaceInfo:
    name: str = ""
    address: str = ""
    city: str = ""
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    resolved_url: str = ""

    @property
    def has_coordinates(self):
        return self.latitude is not None and self.longitude is not None

    def as_json(self):
        data = asdict(self)
        for key in ("latitude", "longitude"):
            data[key] = str(data[key]) if data[key] is not None else None
        return data


# --------------------------------------------------------------------------
# Finding links in text
# --------------------------------------------------------------------------


def find_maps_links(text):
    """Return every Google Maps link in ``text``, in order, without duplicates."""
    links = []
    for match in LINK_RE.finditer(text or ""):
        link = match.group(0).rstrip(TRAILING_PUNCTUATION)
        if link not in links:
            links.append(link)
    return links


def is_maps_link(url):
    return bool(LINK_RE.fullmatch((url or "").strip()))


# --------------------------------------------------------------------------
# Following short links
# --------------------------------------------------------------------------


def _session():
    session = requests.Session()
    session.headers["User-Agent"] = settings.LOOKUP_USER_AGENT
    # Skip Google's EU cookie banner, which otherwise replaces the redirect.
    session.cookies.set("SOCS", "CAI", domain=".google.com")
    session.cookies.set("CONSENT", "YES+", domain=".google.com")
    return session


def _unwrap_consent(url):
    """consent.google.com/...?continue=<real url> -> <real url>."""
    parts = urlsplit(url)
    if parts.hostname and parts.hostname.startswith("consent."):
        target = parse_qs(parts.query).get("continue", [""])[0]
        if target:
            return target
    return url


def expand_link(url, session=None):
    """Follow redirects from a short link until we reach a full Google Maps URL.

    Only the short-link hosts are requested. The final Google Maps page itself
    is never downloaded here: the URL is enough to read the place from.
    """
    session = session or _session()
    current = url.strip()
    for _ in range(MAX_REDIRECTS):
        host = (urlsplit(current).hostname or "").lower()
        if host not in SHORT_LINK_HOSTS:
            return _unwrap_consent(current)
        try:
            response = session.get(current, allow_redirects=False, timeout=settings.LOOKUP_TIMEOUT)
        except requests.RequestException as exc:
            raise MapsLookupError(f"Could not reach Google to open the link ({exc.__class__.__name__}).") from exc
        location = response.headers.get("Location")
        if not location:
            if response.status_code == 404:
                raise MapsLookupError("Google says this link doesn't exist. Check that it was copied in full.")
            raise MapsLookupError(f"Google didn't redirect the link (HTTP {response.status_code}).")
        current = _unwrap_consent(urljoin(current, location))
    raise MapsLookupError("The link redirected too many times.")


# --------------------------------------------------------------------------
# Reading a full Google Maps URL
# --------------------------------------------------------------------------


def _decimal(value):
    try:
        return Decimal(value).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError):
        return None


def _split_name_and_address(text):
    """'Casa Lucio, Calle Cava Baja, 35, 28005 Madrid' -> ('Casa Lucio', 'Calle Cava Baja, 35, 28005 Madrid')."""
    text = " ".join(text.split())
    name, _, address = text.partition(", ")
    return name.strip(), address.strip()


def parse_maps_url(url):
    """Pull the name, address text and coordinates out of a full Google Maps URL."""
    info = PlaceInfo(resolved_url=url)
    parts = urlsplit(url)
    path = unquote_plus(parts.path)
    query = {key: values[0] for key, values in parse_qs(parts.query).items()}

    # Coordinates: prefer the place's own pin (!3d..!4d..) over the map centre (@lat,lng).
    coords = PLACE_COORDS_RE.findall(url)
    if coords:
        lat, lng = coords[-1]
    else:
        viewport = VIEWPORT_COORDS_RE.search(url)
        lat, lng = viewport.groups() if viewport else (None, None)

    # Name and address: /maps/place/<text>/... or ?q=<text> / ?query=<text>
    text = ""
    match = re.search(r"/maps/(?:place|search)/([^/@]+)", path)
    if match:
        text = match.group(1)
    else:
        for key in ("q", "query", "destination", "daddr"):
            if query.get(key):
                text = query[key]
                break

    plain = PLAIN_COORDS_RE.match(text) if text else None
    if plain:
        # The "name" is just coordinates, as when sharing a dropped pin.
        lat, lng = lat or plain.group(1), lng or plain.group(2)
        text = ""

    if lat is None and query.get("ll"):
        plain = PLAIN_COORDS_RE.match(query["ll"])
        if plain:
            lat, lng = plain.groups()

    info.name, info.address = _split_name_and_address(text) if text else ("", "")
    info.latitude, info.longitude = _decimal(lat), _decimal(lng)
    return info


def fetch_page_title(url, session=None):
    """Last resort for links that carry no name (e.g. ?cid=123): read the page title."""
    session = session or _session()
    try:
        response = session.get(url, timeout=settings.LOOKUP_TIMEOUT)
    except requests.RequestException:
        return ""
    match = OG_TITLE_RE.search(response.text)
    if not match:
        return ""
    title = match.group(1).replace(" - Google Maps", "").strip()
    return unquote_plus(title) if title and title.lower() != "google maps" else ""


# --------------------------------------------------------------------------
# OpenStreetMap address lookup
# --------------------------------------------------------------------------


# Nominatim's usage policy allows at most one request per second.
_NOMINATIM_LOCK = threading.Lock()
_NOMINATIM_MIN_INTERVAL = 1.1
_nominatim_last_call = 0.0


def _nominatim(endpoint, params, session):
    global _nominatim_last_call
    params = {**params, "format": "jsonv2", "addressdetails": 1}
    headers = {"Accept-Language": getattr(settings, "LOOKUP_LANGUAGE", "es")}
    with _NOMINATIM_LOCK:
        wait = _NOMINATIM_MIN_INTERVAL - (time.monotonic() - _nominatim_last_call)
        if wait > 0:
            time.sleep(wait)
        try:
            response = session.get(
                f"{NOMINATIM_URL}/{endpoint}", params=params, headers=headers, timeout=settings.LOOKUP_TIMEOUT
            )
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError):
            return None
        finally:
            _nominatim_last_call = time.monotonic()


def _city_from(address):
    for key in ("city", "town", "village", "municipality", "county", "state"):
        if address.get(key):
            return address[key]
    return ""


def _street_from(address):
    street = address.get("road") or address.get("pedestrian") or address.get("square") or ""
    if street and address.get("house_number"):
        street = f"{street}, {address['house_number']}"
    if address.get("postcode"):
        street = f"{street}, {address['postcode']}" if street else address["postcode"]
    return street


# Google shortens Spanish street names ("C. del Gral. Pardiñas"), which
# OpenStreetMap doesn't understand. Expand the common ones before searching.
ABBREVIATIONS = [
    (r"\bC\.(?=\s)", "Calle"),
    (r"\bCl\.?(?=\s)", "Calle"),
    (r"\bAvda\.?(?=\s)", "Avenida"),
    (r"\bAv\.(?=\s)", "Avenida"),
    (r"\bPza\.?(?=\s)", "Plaza"),
    (r"\bPl\.(?=\s)", "Plaza"),
    (r"\bP\.?º(?=\s)", "Paseo"),
    (r"\bPso\.?(?=\s)", "Paseo"),
    (r"\bCtra\.?(?=\s)", "Carretera"),
    (r"\bCjón\.?(?=\s)", "Callejón"),
    (r"\bTrav\.?(?=\s)", "Travesía"),
    (r"\bRda\.?(?=\s)", "Ronda"),
    (r"\bGral\.?(?=\s)", "General"),
    (r"\bDr\.?(?=\s)", "Doctor"),
    (r"\bSta\.?(?=\s)", "Santa"),
    (r"\bSto\.?(?=\s)", "Santo"),
    (r"\bStgo\.?(?=\s)", "Santiago"),
    (r"\bHnos\.?(?=\s)", "Hermanos"),
    (r"\bPje\.?(?=\s)", "Pasaje"),
    (r"\bCrta\.?(?=\s)", "Carretera"),
    (r"\bSra\.?(?=\s)", "Señora"),
]
POSTCODE_CITY_RE = re.compile(r"^(?:[A-Z]{1,2}-?)?\d{4,5}(?:-\d{3,4})?\s+(.+)$")


def expand_abbreviations(text):
    for pattern, replacement in ABBREVIATIONS:
        text = re.sub(pattern, replacement, text)
    return text


def city_from_address_text(address):
    """'Calle X, 1, Chamberí, 28003 Madrid' -> 'Madrid'."""
    last = address.rsplit(",", 1)[-1].strip()
    match = POSTCODE_CITY_RE.match(last)
    return match.group(1).strip() if match else ""


def address_search_variants(name, address):
    """Queries to try, most precise first."""
    segments = [s.strip() for s in expand_abbreviations(address).split(",") if s.strip()]
    variants = []
    if segments:
        variants.append(", ".join(segments))
        # Without the neighbourhood: "Calle X 11, 28010 Madrid"
        street = segments[0]
        if len(segments) > 1 and segments[1].isdigit():
            street = f"{street} {segments[1]}"
        if len(segments) > 2:
            variants.append(f"{street}, {segments[-1]}")
    city = city_from_address_text(address)
    if name and (city or segments):
        variants.append(f"{name}, {city or segments[-1]}")
    if segments and len(segments) > 1:
        # Street only, without the number: lands on the right street at least.
        variants.append(f"{segments[0]}, {segments[-1]}")
    # Remove duplicates, keep order.
    return list(dict.fromkeys(variants))


def reverse_geocode(lat, lng, session=None):
    """Coordinates -> (street address, city)."""
    data = _nominatim("reverse", {"lat": lat, "lon": lng, "zoom": 18}, session or _session())
    if not data or "address" not in data:
        return "", ""
    return _street_from(data["address"]), _city_from(data["address"])


def geocode(text, session=None):
    """Address text -> (lat, lng, city), or (None, None, '') if nothing found."""
    results = _nominatim("search", {"q": text, "limit": 1}, session or _session())
    if not results:
        return None, None, ""
    best = results[0]
    return _decimal(best.get("lat")), _decimal(best.get("lon")), _city_from(best.get("address", {}))


def geocode_place(name, address, session=None):
    """Try each search variant until one finds coordinates."""
    session = session or _session()
    queries = address_search_variants(name, address) if address else [name]
    for query in queries:
        lat, lng, city = geocode(query, session)
        if lat is not None:
            return lat, lng, city
    return None, None, ""


# --------------------------------------------------------------------------
# Putting it together
# --------------------------------------------------------------------------


def lookup_place(url):
    """Turn any Google Maps link into a PlaceInfo. Raises MapsLookupError."""
    url = (url or "").strip()
    if not is_maps_link(url):
        raise MapsLookupError("That doesn't look like a Google Maps link.")

    session = _session()
    info = parse_maps_url(expand_link(url, session))

    if not info.name:
        info.name = fetch_page_title(info.resolved_url, session)

    info.city = city_from_address_text(info.address)
    if info.has_coordinates:
        street, city = reverse_geocode(info.latitude, info.longitude, session)
        info.address = info.address or street
        info.city = info.city or city
    elif info.address or info.name:
        lat, lng, city = geocode_place(info.name, info.address, session)
        info.latitude, info.longitude = lat, lng
        info.city = info.city or city

    if not info.name and not info.has_coordinates:
        raise MapsLookupError("Opened the link but couldn't find a place in it. Please fill the details by hand.")
    return info
