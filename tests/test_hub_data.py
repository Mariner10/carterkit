"""hub.data: a script reads and writes its layout's own records (the local.* verbs)."""
import asyncio

import pytest

from carterkit.layout import Layout
from carterkit.localdata import LocalDataError
from carterkit.script import LinkHub, RecordingLink


def run(coro):
    return asyncio.run(coro)


def ui():
    with Layout("T", id="t", cols=2, rows=2) as layout:
        layout.label("n", text="0", listen="n")
    return layout


class Store:
    """What the app's store answers, enough of it: one collection, pages of two."""

    def __init__(self):
        self.rows = {}
        self.asked = []

    def __call__(self, args):
        verb, p = args["type"], args["payload"]
        self.asked.append((verb, p))
        if verb == "local.describe":
            return {"ok": True, "namespaces": [{"namespace": "main", "collections": [{"name": "readings", "total": len(self.rows)}]}]}
        if p.get("collection") != "readings":
            return {"error": "unknown-collection", "reason": p.get("collection")}
        if verb == "local.upsert":
            ids, new = [], 0
            for r in p["records"]:
                rid = r.get("id") or "auto%d" % (len(self.rows) + 1)
                new += rid not in self.rows
                self.rows[rid] = dict(self.rows.get(rid, {}), **r.get("fields", {})) if p["mode"] == "patch" else dict(r.get("fields", {}))
                ids.append(rid)
            return {"ok": True, "collection": "readings", "inserted": new, "updated": len(ids) - new, "ids": ids, "total": len(self.rows)}
        if verb == "local.delete":
            gone = [i for i in p["ids"] if self.rows.pop(i, None) is not None]
            return {"ok": True, "deleted": len(gone), "total": len(self.rows)}
        if verb == "local.query":
            stage = p.get("stage") or {}
            if "aggregate" in stage:
                return {"ok": True, "shape": "scalar", "value": len(self.rows)}
            keys = sorted(self.rows)
            start = int(p.get("cursor") or 0)
            page = [{"id": k, "fields": self.rows[k]} for k in keys[start:start + 2]]
            reply = {"ok": True, "shape": "rows", "rows": page, "total": len(keys)}
            if start + 2 < len(keys):
                reply["cursor"] = str(start + 2)
            return reply
        return {"error": "bad-request"}


def test_a_script_saves_reads_and_deletes_its_layouts_records():
    async def go():
        store = Store()
        hub = LinkHub(ui(), RecordingLink({"route": store}))
        saved = await hub.data.save("readings", [{"id": "r%d" % i, "fields": {"temp": 20 + i}} for i in range(5)])
        assert saved["inserted"] == 5 and saved["ids"] == ["r0", "r1", "r2", "r3", "r4"] and saved["total"] == 5
        assert [r["id"] for r in await hub.data.rows("readings")] == ["r0", "r1", "r2", "r3", "r4"]    # three pages
        assert (await hub.data.query("readings", {"aggregate": {"op": "count"}}))["value"] == 5
        await hub.data.save("readings", [{"id": "r1", "fields": {"note": "window open"}}], mode="patch")
        assert store.rows["r1"] == {"temp": 21, "note": "window open"}
        assert await hub.data.delete("readings", ["r0", "r4", "never"]) == 2
        described = await hub.data.describe()
        assert described["namespaces"][0]["collections"][0]["total"] == 3
        # many records go 100 at a time
        many = await hub.data.save("readings", [{"id": "m%d" % i, "fields": {}} for i in range(250)])
        assert many["pages"] == 3 and len(many["ids"]) == 250
        assert [len(p["records"]) for v, p in store.asked if v == "local.upsert"][-3:] == [100, 100, 50]
    run(go())


def test_the_stores_refusals_come_back_as_errors_with_its_code():
    async def go():
        hub = LinkHub(ui(), RecordingLink({"route": Store()}))
        with pytest.raises(LocalDataError) as e:
            await hub.data.rows("nothing")
        assert e.value.code == "unknown-collection"
        with pytest.raises(LocalDataError, match="rows\\(\\) is for stages that give records"):
            await hub.data.rows("readings", {"aggregate": {"op": "count"}})
        with pytest.raises(LocalDataError) as e:
            await hub.data.save("readings", [{"id": "x"}], mode="replace-everything")
        assert e.value.code == "bad-request"
        with pytest.raises(LocalDataError) as e:
            await hub.data.save("", [])
        assert e.value.code == "bad-request"
        # an app that does not answer at all
        silent = LinkHub(ui(), RecordingLink({"route": lambda args: 1 / 0}))
        with pytest.raises(LocalDataError) as e:
            await silent.data.describe()
        assert e.value.code == "no-reply"
    run(go())
