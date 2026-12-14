import carterkit


def _errs(action):
    layout = {"name": "L", "version": 1, "tabs": [{"title": "T", "children": [
        {"type": "button", "id": "b", "label": "Go", "position": [0, 0], "action": action}]}]}
    return [f for f in carterkit.validate_layout(layout)
            if f["severity"] == "error" and f["kind"] == "bad_action"]


def test_open_accepted():
    assert _errs({"method": "open", "url": "https://example.com"}) == []
    assert _errs({"method": "open", "url": "shortcuts://run-shortcut?name=x"}) == []


def test_open_blank_url_rejected():
    assert _errs({"method": "open"})
    assert _errs({"method": "open", "url": "  "})


def test_open_javascript_rejected():
    assert _errs({"method": "open", "url": "javascript:alert(1)"})
    assert _errs({"method": "open", "url": "https://"})
