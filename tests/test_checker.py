import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import check_schedule  # noqa: E402


def load(name):
    return json.loads((ROOT / "examples" / name).read_text())


def test_example_schedule_is_clean():
    assert check_schedule.check(load("request.json"), load("schedule.json")) == []


def test_broken_schedule_is_caught():
    problems = check_schedule.check(load("request.json"), load("broken_schedule.json"))
    assert any("slot used twice" in p for p in problems)
    assert any("plays itself" in p for p in problems)


def test_games_alone_are_enough():
    sched = {"games": load("schedule.json")["games"]}
    assert check_schedule.check(load("request.json"), sched) == []


def test_unoffered_slot_and_rest_days():
    req, sched = load("request.json"), {"games": load("schedule.json")["games"]}
    sched["games"][0] = {**sched["games"][0], "time": "23:00"}
    assert any("doesn't offer" in p for p in check_schedule.check(req, sched))
    req["rules"]["min_days_between_games"] = 30
    assert any("days between games" in p for p in check_schedule.check(req, sched))


def test_too_many_meetings():
    req, sched = load("request.json"), {"games": load("schedule.json")["games"]}
    req["rules"]["round_robin"] = 1
    assert any("too many times" in p for p in check_schedule.check(req, sched))


def test_command_line_exit_codes():
    ok = subprocess.run([sys.executable, "check_schedule.py", "examples/request.json", "examples/schedule.json"],
                        cwd=ROOT, capture_output=True, text=True)
    assert ok.returncode == 0 and "no problems found" in ok.stdout
    bad = subprocess.run([sys.executable, "check_schedule.py", "examples/request.json",
                          "examples/broken_schedule.json"], cwd=ROOT, capture_output=True, text=True)
    assert bad.returncode == 1 and "problem:" in bad.stdout


def test_sportspress_sample_layout():
    rows = (ROOT / "examples" / "sportspress.csv").read_text().splitlines()
    assert rows[0] == "Date,Time,Venue,Teams"
    assert len(rows) == 1 + 2 * len(load("schedule.json")["games"])
    assert all(r.startswith(",,,") for r in rows[2::2])


def test_strict_team_times():
    req, sched = load("request.json"), {"games": load("schedule.json")["games"]}
    team = sched["games"][0]["home"]
    early = min(g["time"] for g in sched["games"] if team in (g["home"], g["away"]))
    req["team_times"] = {team: {"earliest": "23:00", "strict": True}}
    assert any("must start" in p and early in p for p in check_schedule.check(req, sched))
    req["team_times"] = {team: {"earliest": "23:00"}}  # a wish, not a rule
    assert check_schedule.check(req, sched) == []


def test_strict_home_fields():
    req, sched = load("request.json"), {"games": load("schedule.json")["games"]}
    g = next(g for g in sched["games"] if not g.get("locked"))
    other = "Field B" if g["field"] == "Field A" else "Field A"
    req["home_fields"] = {g["home"]: {"fields": [other], "strict": True}}
    assert any("must host at" in p and g["field"] in p for p in check_schedule.check(req, sched))
    req["home_fields"] = {g["home"]: {"fields": [other]}}  # a wish, not a rule
    assert check_schedule.check(req, sched) == []
