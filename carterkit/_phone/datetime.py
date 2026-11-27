"""UTC ``datetime(...).timestamp()``: all the core needs to read ISO dates."""


class timezone:
    utc = "UTC"


def _days_from_civil(y, m, d):
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


class datetime:
    def __init__(self, year, month, day, hour=0, minute=0, second=0, microsecond=0, tzinfo=None):
        if not (1 <= month <= 12 and 1 <= day <= 31 and 0 <= hour <= 23
                and 0 <= minute <= 59 and 0 <= second <= 59):
            raise ValueError("date value out of range")
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        if day > (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]:
            raise ValueError("day is out of range for month")
        self.year, self.month, self.day = year, month, day
        self.hour, self.minute, self.second, self.microsecond = hour, minute, second, microsecond
        self.tzinfo = tzinfo

    def timestamp(self):
        days = _days_from_civil(self.year, self.month, self.day)
        return float(days * 86400 + self.hour * 3600 + self.minute * 60 + self.second) + self.microsecond / 1e6
