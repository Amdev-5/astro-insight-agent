"""Tests for zodiac computation and profile enrichment."""

from src.astro.profile import compute_sun_sign, compute_moon_sign, compute_age, build_enriched_profile


def test_sun_sign_leo():
    assert compute_sun_sign("1995-08-20") == "Leo"


def test_sun_sign_aries():
    assert compute_sun_sign("1990-04-05") == "Aries"


def test_sun_sign_capricorn_december():
    assert compute_sun_sign("1988-12-25") == "Capricorn"


def test_sun_sign_capricorn_january():
    assert compute_sun_sign("2000-01-10") == "Capricorn"


def test_sun_sign_pisces():
    assert compute_sun_sign("1995-03-15") == "Pisces"


def test_moon_sign_with_time():
    sign = compute_moon_sign("Leo", "14:30")
    assert sign != "Unknown"


def test_moon_sign_without_time():
    assert compute_moon_sign("Leo", None) == "Unknown"


def test_compute_age():
    age = compute_age("1995-08-20")
    assert age >= 30


def test_build_enriched_profile():
    profile = build_enriched_profile({
        "name": "Ritika",
        "birth_date": "1995-08-20",
        "birth_time": "14:30",
        "birth_place": "Jaipur, India",
    })
    assert profile["sun_sign"] == "Leo"
    assert profile["moon_sign"] != "Unknown"
    assert profile["age"] >= 30
    assert profile["name"] == "Ritika"
