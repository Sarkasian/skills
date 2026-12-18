# League scheduler and standings

Write a Python package `league/` (the empty `league/__init__.py` is already there) for a small football league: teams are registered, a round-robin draw produces fixtures, results come in, the table is worked out with tie-breaks and head-to-head records, and the season is kept in a JSON file driven from a command line. Standard library only; no network, no threads, nothing reads the clock. There is no user to ask: where this description leaves something open, pick the simplest reading and keep it consistent.

## Data

A **season** is a plain dict `{"teams": {...}, "fixtures": [...]}`:

- `teams` maps a team id to `{"id": ID, "name": NAME}`. A team id is a non-empty `str` without whitespace; a name is a `str` that is non-empty once surrounding whitespace is stripped, and it is stored stripped.
- `fixtures` is a list of fixture dicts in draw order: `{"round": R, "home": ID, "away": ID, "home_goals": G, "away_goals": G, "status": S, "forfeit_by": F}`. `round` is an `int` ≥ 1. `status` is one of `"scheduled"`, `"played"`, `"postponed"`, `"forfeit"`. Goals are `None` while the status is `scheduled` or `postponed` and `int` ≥ 0 otherwise. `forfeit_by` is `None` unless the status is `forfeit`, when it is the id of the team that forfeited.

A fixture **has a result** when its status is `played` or `forfeit`; every count, total, points figure and form letter below uses only those, and a forfeit counts exactly like a played match with its stored goals. Wherever a function takes `fixtures`, it takes the list (not the season) and the teams it knows about are exactly those that appear as `home` or `away` in that list, in sorted order of id. `bool` is never accepted as an `int`.

A **table row** is `{"team": ID, "name": NAME, "played": n, "won": n, "drawn": n, "lost": n, "for": n, "against": n, "diff": for − against, "points": n}` with 3 points for a win and 1 for a draw.

Refusals: an unknown team id, or a fixture that does not exist, raises `KeyError` with the id (or the `(round, home, away)` tuple) as its argument; every other refusal raises `ValueError`. When several apply the first one listed wins. Functions change the season in place and return what is stated.

## Layout and behaviour

### `league/teams.py`

- `new_season()` returns a new empty season (a fresh dict each call).
- `add_team(season, team_id, name)` refuses a bad id, then an id already present, then any season whose `fixtures` list is not empty ("the draw has been made"), then a bad name; otherwise stores and returns the team dict.
- `rename_team(season, team_id, name)` changes the name (same name rule) and returns the team dict.
- `remove_team(season, team_id)` deletes the team; refused (ValueError) once fixtures exist; `KeyError` is checked first.
- `team_ids(season)` returns the sorted list of ids.

### `league/fixtures.py`

- `round_robin(ids)` takes a sequence of ids (at least two, no repeats, else ValueError) and returns a list of rounds, each a list of `(home, away)` pairs, by the circle method: if the count is odd append `None` as a bye; with `n` ids, the first id stays fixed and the others rotate: for round `r` (counting from 0 up to `n − 2`) take the others rotated right by `r` places (the last `r` move to the front), put the fixed id in front, and pair position `i` with position `n − 1 − i` for `i` in `0 .. n/2 − 1`; the lower position is home. Pairs involving `None` are dropped.
  So `round_robin(["a", "b", "c", "d"])` is `[[("a", "d"), ("b", "c")], [("a", "c"), ("d", "b")], [("a", "b"), ("c", "d")]]` and `round_robin(["a", "b", "c"])` is `[[("b", "c")], [("a", "c")], [("a", "b")]]`.
- `double_round_robin(ids)` is the single round robin followed by the same rounds with every pair reversed.
- `make_fixtures(season, double=False)` refuses a season that already has fixtures, then fewer than two teams, then appends one `scheduled` fixture per pair (goals and `forfeit_by` `None`), rounds numbered from 1 in order, ids taken in sorted order, and returns the number of fixtures added.

### `league/balance.py`

- `home_counts(fixtures)` returns `{team: (home_games, away_games)}` over all fixtures, whatever their status.
- `imbalance(fixtures)` is the largest `abs(home − away)` over the teams (0 for no fixtures).
- `balance(fixtures)` walks the list in order keeping a running lean per team (starts at 0; +1 each time a team has been home so far, −1 away). For a fixture whose status is `scheduled`, if the home team's lean is greater than the away team's lean *before* the fixture is counted, swap `home` and `away` in place; then count the fixture. Fixtures of any other status are counted but never swapped. Returns the number of swaps.

### `league/results.py`

- `find_fixture(season, round_no, home, away)` returns the first fixture with that round, home and away or raises `KeyError`.
- `has_result(fixture)` is the "has a result" rule.
- `results(season)` lists the fixtures with a result in order.
- `record_result(season, round_no, home, away, home_goals, away_goals)` finds the fixture, refuses goals that are not `int` ≥ 0, refuses a `forfeit` fixture, otherwise stores the goals, sets the status to `played` (also from `postponed`, also over an earlier result) and returns the fixture.
- `clear_result(season, round_no, home, away)` turns a `played` fixture back to `scheduled` with `None` goals and returns it; any other status is refused.

### `league/points.py`

- `match_points(fixture, win=3, draw=1)` returns `(home_points, away_points)` and refuses a fixture without a result.
- `points_table(fixtures, win=3, draw=1)` returns `{team: points}` for every known team.
- `wins_draws_losses(fixtures)` returns `{team: (won, drawn, lost)}`.

### `league/goals.py`

- `goals_for_against(fixtures)` returns `{team: (for, against)}`.
- `goal_difference(fixtures)` returns `{team: for − against}`.
- `biggest_win(fixtures)` returns the first fixture with the largest positive margin, or `None` when no fixture with a result was won.
- `clean_sheets(fixtures)` returns `{team: matches in which the team conceded 0}`.

### `league/tiebreaks.py`

Works on table rows.

- `DEFAULT = ("points", "diff", "for")`.
- `sort_rows(rows, criteria=DEFAULT)` returns a new list ordered by each criterion in turn, larger first, then by `team` ascending.
- `ties(rows, criteria=DEFAULT)` returns the groups of two or more teams equal on every criterion, each group a list of ids in sorted order, groups in table order.
- `positions(rows, criteria=DEFAULT)` returns `{team: position}` where tied teams share the position of the first of them (1, 2, 2, 4).

### `league/h2h.py`

- `record_between(fixtures, a, b)` returns `(a_wins, draws, b_wins)` over the fixtures between those two teams.
- `head_to_head(fixtures, teams)` returns the table rows (shape above, with `name` set to the id) for exactly the given teams counting only fixtures between two of them, in sorted id order.
- `break_tie(fixtures, teams, criteria=("points", "diff", "for"))` orders those head-to-head rows as `sort_rows` would (each criterion larger first, then id ascending) and returns the list of ids.

### `league/table.py`

- `rows(season)` returns the table rows for every team in the season (names from the season), ordered by points, then `diff`, then `for`, all larger first, then by id.
- `HEADER = "Pos Team          P  W  D  L  GF  GA  GD Pts"`.
- `render(table_rows)` returns the text table: `HEADER` then one line per row, position counted from 1, built as `f"{pos:>3} {name[:12]:<12} {played:>2} {won:>2} {drawn:>2} {lost:>2} {for:>3} {against:>3} {gd:>3} {points:>3}"` where `gd` is `"0"` for zero and otherwise the difference with its sign (`+4`, `-2`). Every line ends in `\n`.

### `league/form.py`

- `team_results(fixtures, team)` returns the team's fixtures with a result ordered by round (stable).
- `letters(fixtures, team)` is one `W`, `D` or `L` per such fixture in that order.
- `form(fixtures, team, n=5)` is the last `n` letters (`n` < 1 is refused).
- `streak(fixtures, team)` is `(letter, length)` of the run at the end, `("", 0)` with no results.
- `longest_run(fixtures, team, kinds)` is the longest consecutive run of letters that are in `kinds` (a string such as `"WD"`).

### `league/postpone.py`

- `postpone(season, round_no, home, away)` moves a `scheduled` fixture to `postponed` and returns it (other statuses refused).
- `reschedule(season, round_no, home, away, new_round)` finds the fixture, refuses a round that is not `int` ≥ 1, then a fixture not `postponed`; sets the round and status `scheduled`, returns the fixture.
- `postponed(season)` lists postponed fixtures in order.
- `next_free_round(season)` is one more than the highest round in use (1 with no fixtures).
- `rounds_complete(season)` is the sorted list of rounds in which every fixture has a result.

### `league/forfeits.py`

- `forfeit(season, round_no, home, away, by, goals=3)` finds the fixture, refuses `by` that is neither team, refuses a status other than `scheduled` or `postponed`, then sets status `forfeit`, `forfeit_by`, and goals `0` to the forfeiting side and `goals` to the other; returns the fixture.
- `forfeits_by(season, team)` counts that team's forfeits.
- `forfeit_count(season)` returns `{team: count}` for teams with at least one forfeit, sorted.
- `expelled(season, limit=3)` lists, sorted, the teams with `limit` or more forfeits.

### `league/stats.py`

- `summary(season)` returns a dict with keys in this order: `teams`, `fixtures`, `played`, `forfeits`, `postponed`, `scheduled` (counts by status), `goals` (total in fixtures with a result), `average_goals` (goals per fixture with a result rounded to 2 places, `0.0` with none), `home_wins`, `away_wins`, `draws`.
- `goals_per_round(season)` returns `{round: goals}` for rounds with at least one result, sorted.
- `most_goals_round(season)` returns `(round, goals)` for the round with the most goals (the lowest round on a tie) or `None`.

### `league/save.py`

- `save(season, path)` writes the season as JSON with `indent=2`, `sort_keys=True` and a trailing newline.
- `export_fixtures_csv(season, path)` writes the header `round,home,away,home_goals,away_goals,status,forfeit_by` then one row per fixture in order with `None` written as an empty field, `\n` line endings, and returns the number of fixtures.

### `league/load.py`

- `load(path)` reads the JSON and returns the season. A missing file raises `FileNotFoundError` untouched. `ValueError` for: text that is not JSON; anything that is not a dict with exactly the keys `teams` and `fixtures`; a `teams` that is not a dict whose every value is a dict with `id` equal to its key and a `str` `name`; a `fixtures` that is not a list; a fixture that is not a dict with exactly the seven keys, with `round` an `int` ≥ 1, `home` and `away` two different known teams, a known status, goals `None` or `int` ≥ 0 and `forfeit_by` `None` or one of the two teams.
- `load_or_new(path)` returns `load(path)` or a new empty season when the file does not exist.
- `import_results_csv(season, path)` reads a CSV whose header must be exactly `round,home,away,home_goals,away_goals`; each later row (blank rows skipped; every field stripped of surrounding whitespace) has five fields (ValueError), round and goals whole numbers (ValueError), names a fixture (KeyError with the `(round, home, away)` tuple) that is not a forfeit (ValueError), and gets the result stored with status `played`; returns the number of rows applied.

### `league/cli.py` and `league/__main__.py`

`python3 -m league --file FILE COMMAND ...` with `main(argv=None)` returning the exit status. `--file` is required and comes before the command. Commands:

- `add-team ID NAME` → `added team ID`
- `draw [--double]` → makes the fixtures, then runs `balance` over them → `drew N fixtures in R rounds` (R the highest round number)
- `result ROUND HOME AWAY HOME_GOALS AWAY_GOALS` → `recorded HOME HG-AG AWAY`
- `postpone ROUND HOME AWAY` → `postponed HOME v AWAY`
- `forfeit ROUND HOME AWAY BY` → `forfeit by BY`
- `table` → the rendered table
- `form TEAM` → the team's last five letters, or `no results`; an unknown team is an error
- `summary` → one line `key: value` per key of the summary dict, in its order

The season is read with `load_or_new`; the first five commands save it back after they succeed. A `KeyError` prints `error: unknown X` (X the first argument of the error as `str` gives it, so a tuple prints as `(1, 'a', 'b')`) and any other `ValueError` or `OSError` prints `error: MESSAGE`, both to stderr with exit status 1 and nothing written to the file. Wrong usage exits with status 2 before the file is read or written. Output goes to stdout, one line per item above.
