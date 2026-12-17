# Load a whole league season into SportsPress in one step

SportsPress, the WordPress plugin many leagues use for their site, can import
every game of a season from one CSV file. It doesn't build the schedule for
you, so you need the games first. This page shows the file layout it reads
and the import steps.

## 1. The file layout

Each game takes two rows. The first row has the date, time, venue and home
team; the second row leaves the date blank and names the away team.

```
Date,Time,Venue,Teams
2027/03/06,10:30,Field A,Team 2
,,,Team 3
2027/03/06,10:30,Field B,Team 7
,,,Team 4
```

- **Date:** `yyyy/mm/dd` (you tell the importer which format you used).
- **Time:** 24-hour, like `18:00`.
- **Venue and Teams:** names that don't exist on your site yet are created.

`examples/sportspress.csv` is a full 8-team, 56-game season in this layout.

If your league has several divisions, make one file per division. Each import
puts every game in the same league and season, so one file per division keeps
them apart.

Before importing, run the checker on your schedule:

```
python check_schedule.py request.json schedule.json
```

## 2. Import it

1. In WordPress admin, open **Tools > Import** and choose **Events (CSV)**.
   (Install the importer if WordPress asks.)
2. Upload your file.
3. Pick the event **Format** (League for a regular season), then the
   **League** and **Season** the games belong to.
4. Set **Date Format** to `yyyy/mm/dd`.
5. Check that the columns line up as Date, Time, Venue, Teams, then run the
   import.
6. SportsPress reports how many events it imported and skipped. Open
   **View Events** to check a few games.

## 3. Changing the schedule mid-season

When a field closes or a team drops out, rebuild only the rest of the season
and import a file that holds just the new games. Delete the old future games
in SportsPress first, so the site doesn't show both. Games already played
stay as they are.

## Notes

- The importer also reads results and player rows; leave those columns out
  for a fixture list.
- Source: ThemeBoy's guide to importing events via CSV,
  https://docs.themeboy.com/en/articles/14788145-importing-events-via-csv
