import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main  # noqa: E402


def test_summarize():
    assert main.summarize(2) == "Cold"
    assert main.summarize(12.5) == "Mild"
    assert main.summarize(25) == "Warm"
