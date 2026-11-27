"""Weather Desk: reads the forecast and writes a one-word summary under the gauge.

The layout is layout.json. The gauge and the trend read their numbers themselves; this
script adds the part that needs logic. It runs beside the layout in the CAR-TER app, and on
a computer with:

    carterkit run --phone examples/projects/weather-desk
"""
import asyncio

from carterkit import HubError

NOW = "https://api.weather.example.com/v1/now"


def summarize(temp):
    """Return the text for the summary label."""
    if temp < 5:
        return "Cold"
    if temp < 18:
        return "Mild"
    return "Warm"


async def refresh(hub):
    """Fetch the latest reading and show its summary. Returns the text, or None if offline."""
    try:
        # The key is never in this file: the app fills {{secret:weather_key}} from the Keychain.
        reply = await hub.fetch(NOW, headers={"X-Api-Key": "{{secret:weather_key}}"})
    except HubError:
        return None
    if not reply.ok:
        return None
    text = summarize(reply.json()["temp"])
    await hub.push("summary", text)
    await hub.store.set("summary", text)
    return text


async def run(hub):
    last = await hub.store.get("summary")
    if last:
        await hub.push("summary", last)        # something to show before the first reply
    while True:
        await refresh(hub)
        await asyncio.sleep(600)
