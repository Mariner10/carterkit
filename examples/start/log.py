"""A water log: each glass is a row the app keeps, with today's total, a chart by day and the latest rows. Build: carterkit build log.py; try it: carterkit run log.py."""
from carterkit import Layout

layout = Layout("Water log")
drinks = layout.records("drinks", ml="number", kind="string")
glass = layout.ui.button("Glass", does=drinks.add(ml=250, kind="water"))
tea = layout.ui.button("Tea", does=drinks.add(ml=200, kind="tea"))
today = layout.ui.statTile("Today", value=0, unit="ml", source=drinks.view(total="ml:sum", since="today"))
by_day = layout.ui.chart("By day", source=drinks.view(group="day", total="ml:sum"))
with layout.tab("Latest"):
    latest = layout.ui.list("Latest", source=drinks.view(order="newest", limit=20))
