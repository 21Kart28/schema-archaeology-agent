# Checks you keep

A report goes stale. `checks` turns each confirmed finding into a `.sql` file that returns only the bad rows, and writes down which rows were bad that day. `check` runs the files again, read-only, and fails only on rows that weren't bad before. It exits with 1 when there are new bad rows and with 2 when a check can't run, for example because a column is gone.

This is a real run. The agent (Opus 5.6) explored the OurAirports data of December 25, 2026. The checks were written against the same data as it was on November 21, then run on the December version:

```
$ python scripts/load_field.py              # December, and nycflights13
$ python scripts/load_field.py --november
$ schema-archaeology data/ourairports_nov.sqlite checks results/field/ourairports/agent@claude-opus-5-6/run1/report.json -o checks
wrote 34 checks to checks
$ schema-archaeology data/ourairports.sqlite check checks > today.txt; echo "exit code $?"
exit code 1
$ grep -c ok today.txt; grep "new row" today.txt
28
13_airports_airports_stored_twice_the_extra_row_is_la.sql  1 new row: 613625 (130 known)
14_airports_unlabelled_repeats_same_name_type_and_exa.sql  3 new rows: 613446, 613695, 613704 (2 known)
16_airports_closed_airports_flagged_as_having_schedul.sql  1 new row: 26747 (8 known)
21_runways_headings_of_the_two_ends_of_one_runway_are.sql  1 new row: 240975 (322 known)
23_runways_runway_end_coordinates_are_far_from_the_ai.sql  2 new rows: 248941, 250513 (15 known)
27_airport_frequencies_frequencies_of_500_mhz_and_up.sql   3 new rows: 613362, 613365, 613366 (285 known)
```

Two of these rows changed in that month in a way that doesn't add up. Old Nabire Airport (26747) was marked closed and still says it has scheduled flights. Runway 240975 had headings of 144.4 and 324.4 degrees, which are opposite, and now has 144 and 32.

Check 27 shows the limit. The agent decided that no airport frequency can be above 500 MHz. The three new rows are 1157, 991 and 1575.42 MHz, on entries labelled DME, ILS-DME and SBAS, which are navigation signals that do use that range. A check is only as good as the finding behind it, so read the `.sql` files before you rely on them.

To run them every morning on your own database, commit the folder and add this workflow:

```yaml
on: {schedule: [{cron: "0 6 * * *"}]}
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: pip install git+https://github.com/21Kart28/schema-archaeology-agent
      - run: schema-archaeology "$DATABASE_URL" check checks
        env: {DATABASE_URL: "${{ secrets.DATABASE_URL }}"}
```

The files are plain SQL that returns bad rows, which is also what a dbt singular test is.

## Limits

- A row with no primary key is known by its values, so a second row with the same bad value isn't reported as new.
- On Python 3.11 a SQLite column that was dropped can go unnoticed in a check the model wrote, because SQLite reads an unknown `"name"` as text. From 3.12 on it is reported.
