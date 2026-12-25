# What a script can reach: records, files, sensors, other copies

A package's script runs on each person's own device, beside the layout. This page covers what a
script can do beyond driving its own controls. Everything here runs the same way under
`carterkit run` on a computer and in the CAR-TER app.

## The layout's own records: `hub.data`

A layout can declare records it keeps on the device (`type: "local"` sources). Its lists, charts
and tables read them. A script reads and writes the same records:

```python
await hub.data.save("readings", [{"id": "r1", "fields": {"temp": 21.5}}])
warm = await hub.data.rows("readings", {"where": {"temp": {"gt": 20}}})
count = (await hub.data.query("readings", {"aggregate": {"op": "count"}}))["value"]
await hub.data.delete("readings", ["r1"])
```

`save` takes any number of records (`mode="upsert"`, `"insert"` or `"patch"`). A refusal of the
store is a `carterkit.localdata.LocalDataError` whose `code` is the store's own
(`unknown-collection`, `validation`, `limit`).

## A source on the web: `hub.feed`

```python
@hub.feed("https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json", every=900,
          empty={"gauge": None, "rows": []})
def _(raw):                           # the parsed JSON (text=True: the text)
    latest = raw[-1]
    return {"gauge": float(latest[1]), "source_time": latest[0] + " UTC"}
```

The dict goes to the layout as one frame (`msg_type` is the feed's name, `feed` by default), and
each control takes its part with a value path. Every frame also says how fresh it is: `status`
(`LIVE`, `STALE`, `UNAVAILABLE`), `fetched_at` and `freshness`. Last time's values are shown at once
when the layout opens, also offline. When the source fails they stay and are marked `STALE`; with
none stored, `empty` is shown as `UNAVAILABLE`. Nothing is ever made up. A background wake reads
every feed once. `await hub.feeds["feed"].refresh()` reads now, for a refresh button.

The host goes in `[script] fetch_hosts`. An answer can be at most 1 MB.

## Files the package ships: `hub.files`

Tables, word lists and templates travel in the package. List them in `carter.toml`; the script
reads them by the same path:

```toml
[script]
files = ["tables/*.json", "words.txt"]
```

```python
cities = await hub.files.json("tables/cities.json")
words = (await hub.files.text("words.txt")).split()
```

They are text (UTF-8), read-only, and at most 256 KB each. `carterkit check` refuses a file a
script could not read. Pictures and sounds belong in `assets/`.

## The phone's sensors: `hub.sensor`

The layout asks for a sensor of the phone it runs on; the person allows it once. The script then
gets each reading:

```python
ui.publisher("heading")               # in the layout

@hub.sensor("heading")
async def _(reading):                 # {"sensor", "value", "values", "device_id", "observed_at_ms", "route", ...}
    await needle.push(reading["value"])
```

`hub.readings["heading"]` is the newest reading at any time.

There are twelve sensors: `heading`, `motion`, `barometer`, `device`, `audio`, `location`, `activity`,
`steps`, `network`, `headphones`, `bluetooth` and `presence`. `carterkit doc sensors` has the readings of
each and what it asks the person for; `carterkit.sensors.NAMES` and `carterkit.sensors.readings("steps")`
have them in Python. The last six are sent from CAR-TER 2.0.4; an older app skips a publisher it does not
know. A hub on a computer receives readings with the same handler, also those that come while the app is
behind: [background.md](background.md#one-handler-for-a-sensor).

## Time: `hub.now`, `hub.every`, `hub.daily`

```python
clock = await hub.now()               # {"epoch", "offset", "year", ..., "hour", "minute", "weekday"}

@hub.every(60, now=True)              # every minute while the layout is open, and once at the start
async def _():
    await refresh()

@hub.daily("07:30")                   # at that time on the device's clock
async def _():
    await hub.shared.set("today", [])
```

Timers run while the layout is open. A run that raises is reported and the next one still
happens. `hub.daily` runs only when the layout is open at that moment; for "a new day began", use
`hub.on_day`, which also fires late when the phone slept through midnight:

```python
@hub.on_day
async def _(clock):                   # the date changed while the script runs
    await start_today(hub.day_number(clock))

today = hub.day_number(await hub.now())      # days since 1970: a history kept by day uses it as its key
year, month, day, weekday = hub.date_of(today - 7)
```

## Waking while the layout is closed: `hub.on_wake`

```toml
[script]
wake = ["refresh"]
```

```python
@hub.on_wake
async def _(reason):                  # "refresh" or "daily"
    weather = (await hub.fetch("https://api.example.com/today")).json()
    await hub.store.set("today", weather)
```

Now and then the phone gives the app a few seconds in the background. The app then starts the
scripts of the person's pinned layouts that asked for it, all at once, runs their wake handlers
and stops them again. The phone picks the moment: it can be an hour or a day apart, and it does
not happen while the person has switched background refresh off. Use it to have fresh values
ready when the layout is opened, never as an alarm clock.

## Other copies of the package: `hub.peers`

When a layout is shared, the script on each device can talk to the scripts on the others. Every
copy runs the same code: a copy only listens to copies of its own build.

```python
@hub.peers.on("wave")
async def _(data, sender):            # sender: {"id", "name"}
    await hub.toast(sender["name"] + " waved")

await hub.peers.send("wave", {})      # to everyone; to="<id>" for one copy

hub.peers.present                     # [{"id", "name", "me"}], this device included
hub.peers.on_join(fn); hub.peers.on_leave(fn)
```

One copy is the **host**: the one with the lowest id of those present. Use it for what only one
device should do (deal the cards, poll the web API once for everyone). When the host leaves, the
next one takes over and `on_host` is called.

```python
if hub.peers.is_host:
    await hub.shared.set("deck", shuffled())
```

A message is JSON of at most 12 KB. Nothing is kept for a copy that is away; for that, use
shared values.

## Values every copy keeps: `hub.shared`

```python
hub.shared.bind("score", score_label, 0)      # show it, now and after every change
await hub.shared.set("score", hub.shared.get("score", 0) + 1)

@hub.shared.on_change
async def _(key, value, by): ...
```

Each copy can change a value at any time, also while it is alone or offline. When copies meet,
the newest change of each value wins on all of them. The values are kept in the script's store,
so they survive a restart. All values together can be 48 KB.

Two copies that change the same value at the same moment both end up with one of the two
changes, the same one on both. For a counter that must not lose a press, let the host do the
counting: the others send it a message.

## Alone

A layout that is not shared behaves the same, alone: `present` is this device, `send` reaches
nobody, `shared` is a store, and the device is its own host. A script written for sharing needs
no second code path.

## Another version

A copy that runs another build of the same package is not listened to. It is reported once:

```python
@hub.peers.on_version
async def _(other):                   # {"id", "name", "version", "build", "newer"}
    await hub.toast(other["name"] + " has version " + other["version"])
```

## Testing

`carterkit.testing.PeerRoom` runs several copies in one process:

```python
room = PeerRoom()
a = Session(SOURCE, room.link("a"), peers=room.identity("a")).start()
b = Session(SOURCE, room.link("b"), peers=room.identity("b")).start()
await room.settle()
room.cut("b")        # b goes on alone
room.heal("b")       # and comes back
```
