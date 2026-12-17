# League schedule checker

A small, dependency-free Python script that checks a sports league schedule
against the rules it was built from: no field booked twice, no team in two
places at once, rest days kept, every pair of teams meeting the right number
of times, home and away shared fairly, blackout dates and team conflicts
respected.

Use it to check a schedule you made by hand, one from a spreadsheet, or one
from any generator. It shares no code with any solver on purpose, so a bug in
the tool that built the schedule can't hide itself here.

```
python check_schedule.py examples/request.json examples/schedule.json
```

```
56 games checked
largest home-away gap for one team: 0
largest time-slot spread for one team: 5
no problems found
```

It exits with status 1 when it finds a problem, so it works in scripts and CI.
Try `examples/broken_schedule.json` to see what a problem report looks like.

Python 3.10 or newer, standard library only.

## What it checks

- Every game sits in a time slot the league actually has (field, weekday,
  time, minus blackout dates and days a field is closed).
- No slot is used twice, and no two games on one field overlap.
- No team plays itself, plays a team from another division, or plays on a
  date it said it can't.
- A team that must start inside a window of times (`team_times` with
  `strict: true`) always does.
- A team that must host at its own fields (`home_fields` with
  `strict: true`) only hosts there.
- No team plays more often in a day than allowed (two for doubleheader
  leagues), has overlapping games, or plays with fewer rest days than the
  rule says.
- No pair of teams meets more often than the round robin allows; in a double
  round robin each team hosts its share.
- Games the league locked in place come back exactly as given.
- When restarting mid-season, games already played stay before the restart
  date and new games fall on or after it.
- When the schedule includes a per-team summary, its game counts match the
  games listed.

## The request file

```json
{
  "season": {"start": "2027-03-06", "end": "2027-05-15", "blackout_dates": ["2027-04-03"]},
  "fields": [
    {"name": "Field A",
     "weekly": [{"day": "Wed", "times": ["18:00", "19:30"]},
                {"day": "Sat", "times": ["09:00", "10:30"]}],
     "unavailable_dates": [],
     "extra_slots": [{"date": "2027-05-08", "time": "12:00"}]}
  ],
  "divisions": [{"name": "Open", "teams": ["Team 1", "Team 2", "Team 3", "Team 4"]}],
  "team_unavailable": {"Team 3": ["2027-03-20"]},
  "team_times": {"Team 2": {"earliest": "19:00", "strict": true}},
  "home_fields": {"Team 1": {"fields": ["Field A"], "strict": false}},
  "rules": {"round_robin": 2, "min_days_between_games": 3, "game_minutes": 75,
            "max_games_per_day": 1, "doubleheaders": false},
  "locked_games": [{"date": "2027-04-10", "home": "Team 1", "away": "Team 2",
                    "time": "10:30", "field": "Field A"}]
}
```

Only `season`, `fields` and `divisions` are required. Rule defaults:
`round_robin` 1, `min_days_between_games` 1, `max_games_per_day` 1,
`game_minutes` 60.

## The schedule file

```json
{
  "games": [
    {"date": "2027-03-06", "time": "10:30", "field": "Field A",
     "home": "Team 2", "away": "Team 3"}
  ]
}
```

Optional per game: `played` (a game from earlier in the season, kept as it
was) and `locked` (placed by the league). Optional at the top:
`reschedule_from` (the restart date), `teams` (a per-team summary with
`games`, `home`, `away` and `by_time` counts) and `billable_games`.

## Loading a schedule into SportsPress

[docs/sportspress-import.md](docs/sportspress-import.md) shows how to import
a whole season into the SportsPress WordPress plugin in one step, with a
sample file in `examples/sportspress.csv`.

## License

MIT. See [LICENSE](LICENSE).
