"""Ground time-sensitive answers without touching the user's phone."""
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx


def current_date(timezone="Asia/Kolkata"):
    try:
        today = datetime.now(ZoneInfo(timezone))
    except (ZoneInfoNotFoundError, TypeError, ValueError):
        return {"ok": False, "message": "Ask which time zone the user means."}
    return {"ok": True, "date": today.date().isoformat(), "weekday": today.strftime("%A"), "timezone": timezone}


async def current_weather(city, country_code=None, region=None):
    if not isinstance(city, str) or not 1 <= len(city.strip()) <= 120:
        return {"ok": False, "message": "Ask which town or city the user means."}
    query = {"name": city.strip(), "count": 5, "language": "en"}
    if isinstance(country_code, str) and len(country_code) == 2:
        query["countryCode"] = country_code.upper()
    try:
        async with httpx.AsyncClient(timeout=6) as client:
            found = await client.get("https://geocoding-api.open-meteo.com/v1/search", params=query)
            places = found.raise_for_status().json().get("results", [])
            if region:
                places = [p for p in places if p.get("admin1", "").casefold() == str(region).casefold()]
            if len(places) != 1:
                return {"ok": False, "message": "Clarify the city, state or country.",
                        "options": [", ".join(filter(None, [p["name"], p.get("admin1"), p.get("country")])) for p in places]}
            place = places[0]
            forecast = await client.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": place["latitude"], "longitude": place["longitude"],
                "current": "temperature_2m,weather_code", "timezone": "auto",
            })
            data = forecast.raise_for_status().json()
            current = data["current"]
            return {"ok": True, "source": "Open-Meteo", "city": place["name"], "region": place.get("admin1"),
                    "local_time": current["time"], "temperature_c": current["temperature_2m"],
                    "wmo_weather_code": current["weather_code"]}
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {"ok": False, "message": "Live weather is unavailable right now."}
