from carterkit.hub import seal_request


class _S:
    def seal(self, data):
        return {"enc": data}


def test_seal_request_with_session():
    req = {"msg_type": "x", "v": 1}
    assert seal_request(_S(), req) == {"enc": req}


def test_seal_request_no_session_plaintext():
    req = {"msg_type": "x"}
    assert seal_request(None, req) is req
