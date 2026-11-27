"""Weather Desk script stub. Plain Python, no network.

The app does not run this in 2.0.x. A later app may call summarize() with the latest reading.
"""


def summarize(temp):
    """Return the text for the summary label."""
    if temp < 5:
        return "Cold"
    if temp < 18:
        return "Mild"
    return "Warm"


if __name__ == "__main__":
    print(summarize(12.5))
