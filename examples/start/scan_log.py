"""Scan barcodes into a log the app keeps: each code the camera reads is a row, with no Save button. Build: carterkit build scan_log.py; try it: carterkit run scan_log.py."""
from carterkit import Layout

layout = Layout("Pantry scans")
codes = layout.records("codes", code="string", shelf="string")
scanner = layout.ui.camera("Scan", scan=["barcode"], debounce=5, haptic="success",
                           does=codes.add(code=codes.value, shelf="pantry"))
today = layout.ui.statTile("Scanned today", value=0, source=codes.view(total="count", since="today"))
with layout.tab("Scanned"):
    latest = layout.ui.list("Latest", source=codes.view(order="newest", limit=50))
