"""Checks a solved schedule against its request, independently of the solver.

It shares no code with league_scheduler.py on purpose: a bug in the solver's
model should not be able to hide itself here.
"""
import collections
import datetime as dt
import itertools
import json
import sys

DEFAULTS = {"round_robin": 1, "min_days_between_games": 1, "max_games_per_day": 1, "game_minutes": 60}


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _open_slots(req):
    """Every (date, time, field) the request makes available."""
    s = req["season"]
    start, end = dt.date.fromisoformat(s["start"]), dt.date.fromisoformat(s["end"])
    blackout = set(s.get("blackout_dates", []))
    days = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
    out = set()
    for f in req["fields"]:
        closed = set(f.get("unavailable_dates", []))
        d = start
        while d <= end:
            iso = d.isoformat()
            if iso not in blackout and iso not in closed:
                for w in f.get("weekly", []):
                    if days[w["day"].strip().lower()[:3]] == d.weekday():
                        for t in w["times"]:
                            out.add((iso, dt.time.fromisoformat(t).strftime("%H:%M"), f["name"]))
            d += dt.timedelta(days=1)
        for e in f.get("extra_slots", []):
            out.add((e["date"], dt.time.fromisoformat(e["time"]).strftime("%H:%M"), f["name"]))
    return out


def check(req, res):
    rules = {**DEFAULTS, **req.get("rules", {})}
    length = rules["game_minutes"]
    problems = []
    games = res["games"]
    open_slots = _open_slots(req)
    division = {t: div["name"] for div in req["divisions"] for t in div["teams"]}
    unav = req.get("team_unavailable", {})

    # Teams that must start inside a window of times (team_times with strict: true).
    must = {}
    for t, spec in (req.get("team_times") or {}).items():
        if spec.get("strict"):
            lo = _minutes(dt.time.fromisoformat(spec["earliest"]).strftime("%H:%M")) if spec.get("earliest") else 0
            hi = _minutes(dt.time.fromisoformat(spec["latest"]).strftime("%H:%M")) if spec.get("latest") else 24 * 60
            must[t] = (lo, hi)
    for g in games:
        if g.get("played") or g.get("locked") or not g["time"]:
            continue
        for t in (g["home"], g["away"]):
            if t in must and not must[t][0] <= _minutes(g["time"]) <= must[t][1]:
                problems.append(f"{t} must start between its earliest and latest times, but plays at {g['time']} on {g['date']}")

    # Teams that must host at their own fields (home_fields with strict: true).
    own = {}
    for t, spec in (req.get("home_fields") or {}).items():
        if spec.get("strict"):
            fs = spec.get("fields") or []
            own[t] = {fs} if isinstance(fs, str) else set(fs)
    for g in games:
        if g.get("played") or g.get("locked") or not g["field"]:
            continue
        if g["home"] in own and g["field"] not in own[g["home"]]:
            problems.append(f"{g['home']} must host at {', '.join(sorted(own[g['home']]))}, "
                            f"but hosts at {g['field']} on {g['date']}")

    seen = collections.Counter((g["date"], g["time"], g["field"]) for g in games if g["time"] and g["field"])
    problems += [f"slot used twice: {k}" for k, c in seen.items() if c > 1]

    by_field_day = collections.defaultdict(list)
    team_games = collections.defaultdict(list)
    # Mid-season rescheduling: games already played are kept as they were (even a
    # team that has since left), and every new game falls on or after the restart.
    played_n = sum(1 for g in games if g.get("played"))
    restart = res.get("reschedule_from")
    for g in games:
        if g.get("played"):
            if restart and g["date"] >= restart:
                problems.append(f"played game on or after the restart date: {g}")
            if division.get(g["home"]) is None or division.get(g["away"]) is None:
                # A team that has since left: the game still counts for the team that stayed.
                for t in (g["home"], g["away"]):
                    if t in division:
                        team_games[t].append((g["date"], _minutes(g["time"]) if g["time"] else None))
                continue
        else:
            # A locked game was placed by the league itself and may sit outside the offered fields.
            if not g.get("locked") and (g["date"], g["time"], g["field"]) not in open_slots:
                problems.append(f"game in a slot the request doesn't offer: {g['date']} {g['time']} {g['field']}")
            if restart and g["date"] < restart:
                problems.append(f"new game before the restart date: {g}")
        if g["home"] == g["away"]:
            problems.append(f"team plays itself: {g}")
        if division.get(g["home"]) is None or division.get(g["away"]) is None:
            problems.append(f"unknown team in {g}")
            continue
        if division[g["home"]] != division[g["away"]]:
            problems.append(f"cross-division game {g}")
        start = _minutes(g["time"]) if g["time"] else None
        if start is not None and g["field"]:
            by_field_day[(g["field"], g["date"])].append(start)
        for t in (g["home"], g["away"]):
            team_games[t].append((g["date"], start))
            if g["date"] in unav.get(t, []):
                problems.append(f"{t} plays on unavailable date {g['date']}")

    for (field, date), starts in by_field_day.items():
        starts.sort()
        for a, b in zip(starts, starts[1:]):
            if b - a < length:
                problems.append(f"overlapping games on {field} {date}")

    for t, lst in team_games.items():
        per_day = collections.Counter(d for d, _ in lst)
        # A doubleheader league allows exactly two games a day, whatever the per-day limit says.
        limit = 2 if rules.get("doubleheaders") else rules["max_games_per_day"]
        if max(per_day.values()) > limit:
            problems.append(f"{t} plays too often on one day")
        for d in per_day:
            starts = sorted(m for dd, m in lst if dd == d and m is not None)
            if any(b - a < length for a, b in zip(starts, starts[1:])):
                problems.append(f"{t} has overlapping games on {d}")
        days = sorted(dt.date.fromisoformat(d) for d in per_day)
        for a, b in zip(days, days[1:]):
            if (b - a).days < rules["min_days_between_games"]:
                problems.append(f"{t} has only {(b - a).days} days between games")

    pairs = collections.Counter(frozenset((g["home"], g["away"])) for g in games)
    for div in req["divisions"]:
        for a, b in itertools.combinations(div["teams"], 2):
            if pairs[frozenset((a, b))] > rules["round_robin"]:
                problems.append(f"{a} v {b} played too many times")

    # Home-and-away legs: in a double round robin each team of a pair hosts one meeting.
    rounds = rules["round_robin"]
    if rounds >= 2:
        hosts = collections.defaultdict(list)
        for g in games:
            hosts[frozenset((g["home"], g["away"]))].append((g["home"], bool(g.get("played"))))
        for pair, lst in hosts.items():
            if sum(p for _, p in lst) >= 2:
                continue  # the record says how those games went; nothing to check
            top = max(collections.Counter(h for h, _ in lst).values())
            if top > (rounds + 1) // 2:
                problems.append(f"{' v '.join(sorted(pair))}: one team hosts {top} of {len(lst)} meetings")

    counted = {t: len(v) for t, v in team_games.items()}
    for t, info in res.get("teams", {}).items():
        if info["games"] != counted.get(t, 0):
            problems.append(f"report says {t} plays {info['games']} games, schedule has {counted.get(t, 0)}")
    # Every locked game in the request comes back exactly as given, and only once.
    locked_out = collections.Counter((g["date"], g["home"], g["away"], g["time"] or "", g["field"] or "")
                                     for g in games if g.get("locked"))
    for i, lg in enumerate(req.get("locked_games") or []):
        key = (lg["date"], lg["home"], lg["away"], lg.get("time") or "", lg.get("field") or "")
        if locked_out[key] < 1:
            problems.append(f"locked_games[{i}] is missing or moved")
        locked_out[key] -= 1
    if any(c > 0 for c in locked_out.values()):
        problems.append("a game is marked locked that the request didn't lock")
    locked_n = sum(1 for g in games if g.get("locked"))
    if "billable_games" in res and res["billable_games"] != len(games) - played_n - locked_n:
        problems.append("billable_games doesn't match the number of games")
    return problems


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python check_schedule.py request.json schedule.json")
    with open(sys.argv[1]) as f:
        req = json.load(f)
    with open(sys.argv[2]) as f:
        res = json.load(f)
    p = check(req, res)
    print(f"{len(res['games'])} games checked")
    for line in p:
        print("problem:", line)
    teams = res.get("teams") or {}
    if teams:
        home_spread = [abs(v["home"] - v["away"]) for v in teams.values() if "home" in v]
        time_counts = [list(v["by_time"].values()) for v in teams.values() if v.get("by_time")]
        if home_spread:
            print("largest home-away gap for one team:", max(home_spread))
        if time_counts:
            print("largest time-slot spread for one team:", max(max(c) - min(c) for c in time_counts))
    print("no problems found" if not p else f"{len(p)} problems found")
    sys.exit(1 if p else 0)
