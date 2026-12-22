"""CLI and public audit function. All numerical comparisons use Decimal."""
import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

BAR_COLUMNS = ("market", "symbol", "date", "open", "high", "low", "close",
               "volume", "volume_unit", "available_at")
CAL_COLUMNS = ("market", "date", "session", "close_at")
CLOCK_COLUMNS = ("market", "symbol", "date", "decision_at")

def rows(path, fields):
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f"{path}: missing or duplicate headers")
        missing = set(fields) - set(reader.fieldnames)
        if missing:
            raise ValueError(f"{path}: missing columns: {', '.join(sorted(missing))}")
        for line, row in enumerate(reader, 2):
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"{path}:{line}: malformed CSV row")
            yield line, {k: v.strip() for k, v in row.items()}

def day(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("use YYYY-MM-DD")
    return parsed

def instant(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timestamp needs UTC offset")
    return parsed

def number(value):
    parsed = Decimal(value)
    if not parsed.is_finite():
        raise ValueError("nonfinite numeric value")
    return parsed

def audit(bars, calendar, decisions=None, expected_units=None, universe=None):
    """Audit the supplied CSV paths. Never repairs data or invents bars.

    expected_units: market -> volume unit, e.g. {"XSHG": "shares"}.
    universe: optional set of (market, symbol). If omitted, inferred from bars.
    """
    issues = []
    sessions = {}
    seen = defaultdict(int)
    availability = {}
    instruments = set(universe or ())
    units = defaultdict(set)
    bar_count = 0

    def issue(code, level, key, detail, row=None):
        market, symbol, d = key
        issues.append(dict(code=code, severity=level, market=market,
                           symbol=symbol, date=d, row=row, detail=detail))

    for line, r in rows(calendar, CAL_COLUMNS):
        key = (r["market"], r["date"])
        if not r["market"]:
            raise ValueError(f"calendar row {line}: market required")
        day(r["date"])
        if key in sessions:
            raise ValueError(f"calendar row {line}: duplicate session {key}")
        status = r["session"]
        if status not in {"open", "half", "closed"}:
            raise ValueError(f"calendar row {line}: unknown session {status}")
        if status == "closed" and r["close_at"]:
            raise ValueError(f"calendar row {line}: closed session must have empty close_at")
        close = None if status == "closed" else instant(r["close_at"])
        if close is not None and close.date() != day(r["date"]):
            raise ValueError(f"calendar row {line}: close_at must use exchange-local date")
        sessions[key] = (status, close)
    if not sessions:
        raise ValueError("calendar must contain at least one session")
    for line, r in rows(bars, BAR_COLUMNS):
        bar_count += 1
        key = (r["market"], r["symbol"], r["date"])
        if not all(key[:2]):
            issue("INVALID_KEY", "error", key, "market and symbol required", line)
            continue
        try:
            day(r["date"])
        except ValueError:
            issue("INVALID_DATE", "error", key, "expected YYYY-MM-DD", line)
            continue
        if universe is None:
            instruments.add(key[:2])
        elif key[:2] not in universe:
            issue("OUTSIDE_UNIVERSE", "warning", key, "bar is outside declared universe", line)
        seen[key] += 1
        if seen[key] > 1:
            issue("DUPLICATE_BAR", "error", key, "multiple daily bars", line)
        session = sessions.get((key[0], key[2]))
        if session is None:
            issue("CALENDAR_UNKNOWN", "warning", key, "calendar does not cover this date", line)
        elif session[0] == "closed":
            issue("BAR_ON_CLOSED_SESSION", "error", key, "bar on declared closed date", line)
        try:
            o,h,l,c,v = [number(r[f]) for f in ("open","high","low","close","volume")]
            if min(o,h,l,c) <= 0 or v < 0:
                issue("INVALID_RANGE", "error", key, "prices must be positive and volume nonnegative", line)
            if h < max(o,l,c) or l > min(o,h,c):
                issue("OHLC_INCONSISTENT", "error", key, "high/low do not bound open and close", line)
        except (ValueError, InvalidOperation):
            issue("INVALID_NUMERIC", "error", key, "missing, invalid or nonfinite OHLCV", line)
        unit = r["volume_unit"]
        if unit not in {"shares","lots","contracts"}:
            issue("UNKNOWN_VOLUME_UNIT", "error", key, "explicit supported unit required", line)
        else:
            units[key[:2]].add(unit)
            expected = (expected_units or {}).get(key[0])
            if expected and unit != expected:
                issue("VOLUME_UNIT_MISMATCH", "error", key, f"declared {unit}; expected {expected}", line)
        try:
            at = instant(r["available_at"])
            availability.setdefault(key, []).append(at)
            if session and session[1] and at < session[1]:
                issue("PRE_CLOSE_DAILY_BAR", "error", key, "complete daily bar available before declared close", line)
        except ValueError:
            issue("INVALID_AVAILABLE_AT", "error", key, "timestamp required with explicit UTC offset", line)
    if not bar_count:
        issue("EMPTY_BARS", "warning", ("","",""), "no bars supplied; no observed coverage")
    for (m,s), u in sorted(units.items()):
        if len(u) > 1:
            issue("MIXED_VOLUME_UNITS", "error", (m,s,""), ", ".join(sorted(u)))
    for m,s in sorted(instruments):
        covered = False
        for (market,d), (status, _) in sorted(sessions.items()):
            if m != market:
                continue
            covered = True
            if status != "closed" and (m,s,d) not in seen:
                issue("MISSING_BAR", "error", (m,s,d), f"expected {status} session; no bar")
        if not covered:
            issue("MARKET_UNCOVERED", "warning", (m,s,""), "market absent from calendar")
    if decisions:
        for line,r in rows(decisions,CLOCK_COLUMNS):
            key = (r["market"],r["symbol"],r["date"])
            try:
                day(key[2])
                decision = instant(r["decision_at"])
            except ValueError:
                issue("INVALID_DECISION", "error", key, "invalid date or timestamp", line)
                continue
            times = availability.get(key, [])
            if seen[key] != 1 or len(times) != 1:
                issue("DECISION_BAR_UNKNOWN", "error", key, "no unique bar with known availability", line)
            elif times[0] > decision:
                issue("LOOKAHEAD", "error", key, "bar arrives after decision time", line)
    return {"bars": bar_count, "calendar_sessions": len(sessions),
            "universe": "explicit" if universe is not None else "observed symbols only",
            "errors": sum(i["severity"]=="error" for i in issues),
            "warnings": sum(i["severity"]=="warning" for i in issues),
            "issues": issues}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bars")
    parser.add_argument("--calendar", required=True)
    parser.add_argument("--decisions")
    parser.add_argument("--unit", action="append", default=[], metavar="MARKET=UNIT")
    parser.add_argument("--symbol", action="append", default=[], metavar="MARKET:SYMBOL",
                        help="declare expected universe (repeatable)")
    parser.add_argument("--format", choices=["json","text"], default="text")
    parser.add_argument("--output", type=Path)
    try:
        args = parser.parse_args(argv)
        units = {}
        for item in args.unit:
            market, unit = item.split("=", 1)
            if not market or unit not in {"shares","lots","contracts"} or market in units:
                raise ValueError("invalid or duplicate --unit MARKET=UNIT")
            units[market] = unit
        universe = set()
        for item in args.symbol:
            market,symbol = item.split(":",1)
            if not market or not symbol:
                raise ValueError("invalid --symbol MARKET:SYMBOL")
            universe.add((market,symbol))
        report = audit(args.bars, args.calendar, args.decisions, units, universe or None)
        if args.format == "json":
            result = json.dumps(report, ensure_ascii=False, indent=2)
        else:
            result = f'{report["bars"]} bars; {report["errors"]} errors; {report["warnings"]} warnings; {report["universe"]}'
            for i in report["issues"]:
                result += "\n" + f'{i["severity"].upper()} {i["code"]} {i["market"]}:{i["symbol"]} {i["date"]} {i["detail"]}'
        if args.output:
            inputs = [Path(p).resolve() for p in (args.bars,args.calendar,args.decisions) if p]
            if args.output.resolve() in inputs:
                raise ValueError("output must not overwrite an input")
            args.output.write_text(result+"\n", encoding="utf-8")
        else:
            print(result)
        return 1 if report["errors"] else 0
    except (ValueError, OSError, csv.Error) as exc:
        print(f"market_session_audit: {exc}", file=sys.stderr)
        return 2
