import json
import os

import pytest

from carterkit import links

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "links.json")
SIBLING = "/nas/home/Atlas/projects/CAR-TER-workspace/CAR-TER/contract/links.json"
URLS = {f["url"] for f in json.load(open(FIX))["fixtures"]}


def test_app_links_and_beta():
    assert links.app_link("handoff", "h_abc123", beta=True) in URLS
    assert links.app_link("handoff", "h_abc123", beta=True, scheme=True) in URLS
    assert links.app_link("join", query={"invite": "basecamp-crew"}, fragment="k=c2VjcmV0") in URLS


def test_fixtures_match_contract_copy():
    assert json.load(open(SIBLING)) == json.load(open(FIX))
