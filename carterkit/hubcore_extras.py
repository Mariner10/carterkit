"""The confirm prompt, list paging and sheets: the part of a hub that runs anywhere.

``CoreExtras`` is mixed into both hubs (:class:`carterkit.Hub` on a computer,
:class:`carterkit.link.LinkHub` beside the layout), so a script calls ``hub.confirm()``,
``@hub.pages(...)``, ``hub.open_sheet()`` and ``hub.close_sheet()`` the same way on both
and the app gets the same payloads. App contracts: ControlDocs `list.md`, app docs
HUB-PROMPT.md and HUB-SHEET.md.

``hub.confirm()`` routes a ``prompt`` and waits for the ``prompt_reply`` broadcast;
``open_sheet`` / ``close_sheet`` route a ``sheet`` (the close comes back as the
``sheet_closed`` broadcast); ``@hub.pages(...)`` answers a paged list's request action.
"""
from __future__ import annotations

import asyncio
import logging

from ._compat import is_awaitable, merged, random_hex
from .hubcore import HubError, _set_path

log = logging.getLogger("carterkit.hub")

_TOKENS = ("offset", "limit", "cursor", "query", "req")


def _page_frame(items, *, offset: int, limit: int, cursor, total, query, req) -> dict:
    """The page object a paged list reads: items plus the echoes it matches on."""
    page: dict = {"items": list(items), "offset": offset, "query": query, "req": req}
    if cursor is not None:
        page["cursor"] = cursor
    if total is not None:
        page["total"] = total
    if cursor is not None:
        more = True
    elif total is not None:
        more = offset + len(page["items"]) < total
    else:
        more = len(page["items"]) >= limit
    page["more"] = bool(more)
    return page


class CoreExtras:
    """Mixin for a :class:`carterkit.hubcore.HubCore`: confirm(), pages() and sheets."""

    #: Prompts waiting for the person: prompt id -> [Event, choice].
    _prompt_waiters = None

    # ─── confirm (routed `prompt` → `prompt_reply`) ──────────────────────────
    async def confirm(self, title: str, message: str | None = None, *,
                      confirm_label: str = "OK", destructive: bool = False,
                      cancel_label: str = "Cancel", timeout_s: float = 60) -> str:
        """Ask the user to confirm something in the app's own frame; returns
        ``'confirm'``, ``'cancel'``, ``'timeout'`` or ``'busy'``. Raises
        :class:`HubError` when the app refuses the prompt outright (not this hub's
        layout, invalid request) or no device is on the channel."""
        if self._prompt_waiters is None:
            self._prompt_waiters = {}
        waiters = self._prompt_waiters
        handlers = self._demux.setdefault("prompt_reply", [])
        if self._on_prompt_reply not in handlers:
            handlers.append(self._on_prompt_reply)
        timeout_s = max(5, min(300, timeout_s))
        pid = random_hex(16)
        payload: dict = {"id": pid, "title": title[:80], "hub": self.name,
                         "from": self.name, "timeoutS": timeout_s,
                         "confirm": {"label": confirm_label,
                                     "role": "destructive" if destructive else "default"},
                         "cancel": {"label": cancel_label}}
        if message:
            payload["message"] = message
        slot = [asyncio.Event(), None]
        waiters[pid] = slot
        try:
            res = await self._hub_route("prompt", payload)
            if res.get("ok") is False:
                if res.get("reason") == "busy":
                    return "busy"
                raise HubError(f"the app refused the prompt: {res.get('reason') or 'no reason'}")
            try:
                await asyncio.wait_for(slot[0].wait(), timeout_s + 5)
            except asyncio.TimeoutError:
                return "timeout"
            return slot[1]
        finally:
            waiters.pop(pid, None)

    def _on_prompt_reply(self, data) -> None:
        slot = (self._prompt_waiters or {}).get((data or {}).get("id"))
        if slot is not None and not slot[0].is_set():
            slot[1] = data.get("choice") or "cancel"
            slot[0].set()

    # ─── list paging ─────────────────────────────────────────────────────────
    def _paged_list(self, target) -> dict:
        ctrl = None
        if isinstance(target, str) and target in self._index:
            ctrl = self._index[target]
        elif isinstance(target, str):
            for c in self._index.values():
                if isinstance(c.get("paging"), dict) and c["paging"].get("replyType") == target:
                    ctrl = c
                    break
        else:
            ctrl = self._control(target)
        if not ctrl or not isinstance(ctrl.get("paging"), dict):
            raise HubError(f"no list with `paging` matches {target!r} — give pages() a "
                           f"paged list's id or its paging.replyType")
        return ctrl

    def pages(self, target, fn=None):
        """Answer a paged list. ``target`` is the list (handle or id) or its
        ``paging.replyType``. The handler gets ``(offset, limit, cursor, query)`` and
        returns the page's items, or ``(items, next_cursor, total)``; it may be sync
        or async. The reply is broadcast as the list's ``replyType`` with the
        request's ``req``/``query`` echoed. Usable as ``@hub.pages("catalogue")``."""
        if fn is None:
            return lambda f: self.pages(target, f) or f
        ctrl = self._paged_list(target)
        paging = ctrl["paging"]
        req_action = paging.get("request") or {}
        payload = req_action.get("payload") if isinstance(req_action, dict) else None
        mt = isinstance(payload, dict) and payload.get("msg_type")
        if not mt:
            raise HubError(f"list '{ctrl.get('id')}' paging.request has no payload msg_type "
                           f"— nothing to demux on")
        keys = {tok: tok for tok in _TOKENS}           # token -> payload key
        for k, v in payload.items():
            if isinstance(v, str) and v.startswith("{{") and v.endswith("}}") \
                    and v[2:-2].strip() in _TOKENS:
                keys[v[2:-2].strip()] = k
        reply_type = paging.get("replyType")
        if not reply_type:
            raise HubError(f"list '{ctrl.get('id')}' paging has no replyType")
        reply_path = paging.get("replyPath")
        default_limit = int(paging.get("pageSize") or 50)

        async def _serve(data):
            def get(tok):
                return data.get(keys[tok])
            try:
                offset = int(get("offset") or 0)
                limit = int(get("limit") or default_limit)
            except (TypeError, ValueError):
                log.warning("page request with a non-numeric offset/limit ignored: %r", data)
                return
            cursor, query, req = get("cursor"), get("query") or "", get("req")
            try:
                res = fn(offset, limit, cursor, query)
                if is_awaitable(res):
                    res = await res
            except Exception:
                log.exception("pages handler for %r failed", ctrl.get("id"))
                return                                  # the list re-asks after 8 s
            nxt = total = None
            if isinstance(res, tuple):
                items, nxt, total = (list(res) + [None, None])[:3]
            else:
                items = res
            page = _page_frame(items or [], offset=offset, limit=limit, cursor=nxt,
                               total=total, query=query, req=req)
            frame: dict = {"req": req}
            if reply_path:
                _set_path(frame, reply_path, page)
            else:
                frame.update(page)
            await self.broadcast(reply_type, frame)

        self._demux.setdefault(mt, []).append(_serve)
        return fn

    # ─── sheet (routed `sheet` → `sheet_closed`) ─────────────────────────────
    async def _route_sheet(self, payload: dict) -> dict:
        payload.setdefault("from", self.name)
        res = await self._hub_route("sheet", payload)
        if res.get("ok") is False:
            raise HubError(f"the app refused the sheet: {res.get('reason') or 'no reason'}")
        return res

    async def open_sheet(self, group_id: str | None = None, group: dict | None = None,
                         title: str | None = None, style: str | None = None, *,
                         id: str | None = None) -> str:
        """Open a group in the app's foreground container (full screen or a large sheet).

        Give ``group_id`` (a group of the layout on screen, laid out by its ``expand``
        block) or ``group`` (a group definition of your own: ``{grid, children}``).
        ``style`` is ``"fullScreen"`` (default) or ``"sheet"``. Returns the sheet id
        (generated unless ``id`` is given; send the same ``id`` again to replace an open
        sheet's content in place). Handle the close with
        ``@hub.on("sheet_closed")`` (``{"id", "reason"}``). Raises :class:`HubError` when
        the app refuses (``not-hub``, ``invalid``, ``not-found``, ``busy``)."""
        if (group_id is None) == (group is None):
            raise HubError("open_sheet needs exactly one of group_id or group")
        if style is not None and style not in ("fullScreen", "sheet"):
            raise HubError(f"style must be 'fullScreen' or 'sheet', got {style!r}")
        sid = (id or random_hex(16))[:64]
        payload: dict = {"id": sid}
        if group_id is not None:
            payload["groupId"] = group_id
        else:
            payload["group"] = merged({"type": "group"}, group)
        if title:
            payload["title"] = title[:80]
        if style:
            payload["style"] = style
        await self._route_sheet(payload)
        return sid

    async def close_sheet(self, id: str) -> bool:
        """Close the hub's open sheet ``id``. Returns True when it was closed; the
        app answers ``not-found`` for a sheet that isn't open, which raises
        :class:`HubError`."""
        res = await self._route_sheet({"id": id, "close": True})
        return bool(res.get("closed", True))
