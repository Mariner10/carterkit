import asyncio
import types

import pytest

from carterkit.hub import Hub, HubError, E2EEMismatchError


def _hub(session):
    h = Hub.__new__(Hub)

    async def first_peer():
        return {"id": "d1"}

    async def request(*a, **kw):
        raise asyncio.TimeoutError()

    h._first_peer = first_peer
    h.client = types.SimpleNamespace(_session=session, _seal=lambda p: p, _open=lambda r: r,
                                     _sock=types.SimpleNamespace(request=request))
    return h


def test_e2ee_mismatch_named_on_timeout_with_session():
    with pytest.raises(E2EEMismatchError) as ei:
        asyncio.run(_hub(object()).route("x", {}, timeout=0.1))
    assert "E2EE mismatch" in str(ei.value)
    assert isinstance(ei.value, HubError)


def test_e2ee_mismatch_not_raised_without_session():
    with pytest.raises(asyncio.TimeoutError) as ei:
        asyncio.run(_hub(None).route("x", {}, timeout=0.1))
    assert not isinstance(ei.value, E2EEMismatchError)
