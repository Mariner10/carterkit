"""Stand-in for ``logging`` on the phone engine: named loggers that hand lines to one sink.

The runtime sets the sink with ``set_sink(fn)``; ``fn(level_name, logger_name, text)``.
Without a sink, lines are dropped.
"""
DEBUG, INFO, WARNING, ERROR, CRITICAL = 10, 20, 30, 40, 50
_NAMES = {DEBUG: "debug", INFO: "info", WARNING: "warning", ERROR: "error", CRITICAL: "critical"}
_sink = None
_loggers = {}


def set_sink(fn):
    global _sink
    _sink = fn


class Logger:
    def __init__(self, name):
        self.name = name
        self.level = INFO

    def setLevel(self, level):
        self.level = level

    def isEnabledFor(self, level):
        return level >= self.level

    def log(self, level, msg, *args):
        if _sink is None or level < self.level:
            return
        try:
            text = msg % args if args else str(msg)
        except Exception:
            text = str(msg)
        _sink(_NAMES.get(level, "info"), self.name, text)

    def debug(self, msg, *args):
        self.log(DEBUG, msg, *args)

    def info(self, msg, *args):
        self.log(INFO, msg, *args)

    def warning(self, msg, *args):
        self.log(WARNING, msg, *args)

    def error(self, msg, *args):
        self.log(ERROR, msg, *args)

    def exception(self, msg, *args):
        self.log(ERROR, msg, *args)

    def critical(self, msg, *args):
        self.log(CRITICAL, msg, *args)


def getLogger(name="root"):
    if name not in _loggers:
        _loggers[name] = Logger(name)
    return _loggers[name]
