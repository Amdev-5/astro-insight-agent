"""Zodiac computation from birth date using kerykeion (Vedic) and flatlib (Western)."""

import logging
from datetime import datetime, date

logger = logging.getLogger(__name__)

# ─── Western Sun Sign (date-based, always works) ─────────────────────────

ZODIAC_DATES = [
    ("Capricorn", (1, 1), (1, 19)),
    ("Aquarius", (1, 20), (2, 18)),
    ("Pisces", (2, 19), (3, 20)),
    ("Aries", (3, 21), (4, 19)),
    ("Taurus", (4, 20), (5, 20)),
    ("Gemini", (5, 21), (6, 20)),
    ("Cancer", (6, 21), (7, 22)),
    ("Leo", (7, 23), (8, 22)),
    ("Virgo", (8, 23), (9, 22)),
    ("Libra", (9, 23), (10, 22)),
    ("Scorpio", (10, 23), (11, 21)),
    ("Sagittarius", (11, 22), (12, 21)),
    ("Capricorn", (12, 22), (12, 31)),
]

# Fallback stub mapping if libraries unavailable
MOON_SIGN_STUB = {
    "Aries": "Scorpio", "Taurus": "Capricorn", "Gemini": "Aquarius",
    "Cancer": "Taurus", "Leo": "Scorpio", "Virgo": "Gemini",
    "Libra": "Cancer", "Scorpio": "Pisces", "Sagittarius": "Aries",
    "Capricorn": "Virgo", "Aquarius": "Leo", "Pisces": "Sagittarius",
}

# Known city coordinates for kerykeion (lat, lng)
CITY_COORDS = {
    "jaipur": (26.9124, 75.7873),
    "delhi": (28.6139, 77.2090),
    "mumbai": (19.0760, 72.8777),
    "kolkata": (22.5726, 88.3639),
    "chennai": (13.0827, 80.2707),
    "bangalore": (12.9716, 77.5946),
    "bengaluru": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "pune": (18.5204, 73.8567),
    "lucknow": (26.8467, 80.9462),
    "new york": (40.7128, -74.0060),
    "london": (51.5074, -0.1278),
}


def _parse_city(birth_place: str | None) -> tuple[float, float, str] | None:
    """Extract coordinates from birth place string."""
    if not birth_place:
        return None
    city = birth_place.split(",")[0].strip().lower()
    coords = CITY_COORDS.get(city)
    if coords:
        return coords[0], coords[1], city.title()
    return None


def compute_sun_sign(birth_date_str: str) -> str:
    """Compute Western sun sign from birth date string (YYYY-MM-DD)."""
    dt = datetime.strptime(birth_date_str, "%Y-%m-%d").date()
    month, day = dt.month, dt.day
    for sign, (sm, sd), (em, ed) in ZODIAC_DATES:
        if (month == sm and day >= sd) or (month == em and day <= ed):
            return sign
    return "Unknown"


def compute_vedic_chart(
    birth_date_str: str,
    birth_time: str | None = None,
    birth_place: str | None = None,
) -> dict:
    """Compute Vedic birth chart using kerykeion library.

    Returns dict with moon_sign, ascendant, and planetary positions.
    Falls back to stub values if kerykeion is unavailable or data is insufficient.
    """
    if not birth_time or not birth_place:
        return {}

    coords = _parse_city(birth_place)
    if not coords:
        logger.info(f"City not found in coords database: {birth_place}")
        return {}

    try:
        from kerykeion import AstrologicalSubject

        dt = datetime.strptime(birth_date_str, "%Y-%m-%d")
        hour, minute = map(int, birth_time.split(":"))

        subject = AstrologicalSubject(
            "User",
            dt.year, dt.month, dt.day,
            hour, minute,
            lng=coords[1], lat=coords[0],
            city=coords[2],
            zodiac_type="Sidereal",  # Vedic = Sidereal zodiac
            sidereal_mode="LAHIRI",
        )

        result = {
            "moon_sign": subject.moon.sign if hasattr(subject, "moon") else None,
            "ascendant": subject.first_house.sign if hasattr(subject, "first_house") else None,
            "sun_vedic": subject.sun.sign if hasattr(subject, "sun") else None,
            "planets": {},
        }

        # Extract planetary positions
        for planet_name in ["sun", "moon", "mars", "venus", "mercury", "jupiter", "saturn"]:
            planet = getattr(subject, planet_name, None)
            if planet:
                result["planets"][planet_name.title()] = {
                    "sign": planet.sign,
                    "degree": round(planet.position, 2) if hasattr(planet, "position") else None,
                    "house": planet.house if hasattr(planet, "house") else None,
                }

        logger.info(f"Kerykeion Vedic chart computed: Moon={result['moon_sign']}, Asc={result['ascendant']}")
        return result

    except ImportError:
        logger.info("kerykeion not installed, skipping Vedic chart computation")
        return {}
    except Exception as e:
        logger.warning(f"Kerykeion computation failed: {e}")
        return {}


def compute_western_chart(
    birth_date_str: str,
    birth_time: str | None = None,
    birth_place: str | None = None,
) -> dict:
    """Compute Western birth chart using flatlib library.

    Returns dict with moon_sign, ascendant from Western tropical zodiac.
    Falls back gracefully if flatlib is unavailable.
    """
    if not birth_time or not birth_place:
        return {}

    coords = _parse_city(birth_place)
    if not coords:
        return {}

    try:
        from flatlib.datetime import Datetime
        from flatlib.geopos import GeoPos
        from flatlib.chart import Chart
        from flatlib import const

        dt = datetime.strptime(birth_date_str, "%Y-%m-%d")
        hour, minute = map(int, birth_time.split(":"))
        time_str = f"{hour:02d}:{minute:02d}"
        date_str = f"{dt.year}/{dt.month:02d}/{dt.day:02d}"

        flat_dt = Datetime(date_str, time_str, "+05:30")  # IST default
        pos = GeoPos(coords[0], coords[1])
        chart = Chart(flat_dt, pos)

        moon = chart.get(const.MOON)
        asc = chart.get(const.ASC)

        result = {
            "western_moon_sign": moon.sign if moon else None,
            "western_ascendant": asc.sign if asc else None,
            "western_planets": {},
        }

        for planet_id in [const.SUN, const.MOON, const.MARS, const.VENUS,
                          const.MERCURY, const.JUPITER, const.SATURN]:
            planet = chart.get(planet_id)
            if planet:
                result["western_planets"][planet_id] = {
                    "sign": planet.sign,
                    "degree": round(planet.lon, 2) if hasattr(planet, "lon") else None,
                }

        logger.info(f"Flatlib Western chart computed: Moon={result['western_moon_sign']}")
        return result

    except ImportError:
        logger.info("flatlib not installed, skipping Western chart computation")
        return {}
    except Exception as e:
        logger.warning(f"Flatlib computation failed: {e}")
        return {}


def compute_moon_sign(
    sun_sign: str,
    birth_time: str | None = None,
    birth_place: str | None = None,
    birth_date: str | None = None,
) -> str:
    """Compute moon sign using available libraries, falling back to stub."""
    # Try kerykeion (Vedic) first
    if birth_date and birth_time and birth_place:
        vedic = compute_vedic_chart(birth_date, birth_time, birth_place)
        if vedic.get("moon_sign"):
            return vedic["moon_sign"]

        # Try flatlib (Western) as fallback
        western = compute_western_chart(birth_date, birth_time, birth_place)
        if western.get("western_moon_sign"):
            return western["western_moon_sign"]

    # Final fallback: stub
    if not birth_time:
        return "Unknown"
    return MOON_SIGN_STUB.get(sun_sign, "Unknown")


def compute_age(birth_date_str: str) -> int:
    dt = datetime.strptime(birth_date_str, "%Y-%m-%d").date()
    today = date.today()
    return today.year - dt.year - ((today.month, today.day) < (dt.month, dt.day))


def build_enriched_profile(user_profile: dict) -> dict:
    """Build enriched profile with computed zodiac info from both Vedic and Western systems."""
    birth_date = user_profile["birth_date"]
    birth_time = user_profile.get("birth_time")
    birth_place = user_profile.get("birth_place")

    sun_sign = compute_sun_sign(birth_date)
    moon_sign = compute_moon_sign(sun_sign, birth_time, birth_place, birth_date)
    age = compute_age(birth_date)

    result = {
        **user_profile,
        "sun_sign": sun_sign,
        "moon_sign": moon_sign,
        "age": age,
    }

    # Add Vedic chart data if available
    if birth_time and birth_place:
        vedic = compute_vedic_chart(birth_date, birth_time, birth_place)
        if vedic:
            result["vedic_chart"] = vedic
            if vedic.get("ascendant"):
                result["ascendant"] = vedic["ascendant"]
            if vedic.get("sun_vedic"):
                result["vedic_sun_sign"] = vedic["sun_vedic"]

        # Add Western chart data
        western = compute_western_chart(birth_date, birth_time, birth_place)
        if western:
            result["western_chart"] = western

    return result
