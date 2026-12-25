"""
Build the Power BI project (PBIP): data model, measures and four report pages.

    python build_dashboard.py            reads the tables from GitHub (for scheduled refresh online)
    python build_dashboard.py --local    reads them from this folder

Only needed after a design change: the daily update changes the data, not the report.
"""
import json
import shutil
import sys
import uuid
from hashlib import md5
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "NBA Playoff Forecast"
SM, RP = ROOT / f"{NAME}.SemanticModel", ROOT / f"{NAME}.Report"
GITHUB = "https://raw.githubusercontent.com/JohnAnalytics0315/nba-playoff-forecast/main/outputs/dashboard/"
LOCAL = "--local" in sys.argv
MEASURE_TABLE = "Key measures"          # "Measures" itself is a reserved name in Power BI
SOURCE = next((a for a in sys.argv[1:] if not a.startswith("--")), str(ROOT / "outputs" / "dashboard") if LOCAL else GITHUB)
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
THEME, BASE = "NBAPlayoffForecast.json", "CY24SU10"

INK, MUTED, PANEL, LINE = "#F3F5F9", "#A4AEC0", "#10151F", "#2A303C"
ORANGE, GRAY, BLUE, GREEN, RED = "#FF7A2F", "#7D889C", "#4A9BF5", "#46D186", "#FF7B7B"
SEMI, SANS = "Segoe UI Semibold", "Segoe UI"

# ------------------------------------------------------------------ data model
# table: (csv file, {csv column: type}); d = date, i = whole number, n = number, p = percent, t = text
TABLES = {
    "Forecast": ("forecast", "date:d date_label:t recent_week:i is_latest:i team:t conference:t order:i place:i record:t projected_wins:w "
                 "likely_range:t playoff_chance:p top_6_chance:p play_in_chance:p change_7_days:p last_10_wins:i games_left:i forecast:t "
                 "chance_if_back:p week:t place_text:t chance_text:t top_6_text:t play_in_text:t back_text:t change_text:t court_kind:t "
                 "court_x:i court_y:i court_width:i"),
    "Team": ("teams", "team:t conference:t players_missing:t chance_now_text:t chance_back_text:t gain_if_back:p gain_rank:i"),
    "Season": ("seasons", "season:i season_label:t short_label:t choice:t is_current:i is_tested:i newest_first:i"),
    "Stage": ("stages", "stage:i stage_label:t is_now:i"),
    "Games": ("games", "team:t game:i date:d date_text:t opponent:t score:t result:t margin:i win_chance:p win_chance_text:t games_ago:i games_ahead:i"),
    "Final places": ("final_places", "team:t place:i probability:p zone:t probability_text:t zone_order:i"),
    "Missing players": ("missing_players", "team:t player:t last_played:d last_played_text:t games_missed:i value:n is_star:i"),
    "Team strengths": ("team_strengths", "team:t statistic:t order:i value:n rank:i rank_text:t band:t"),
    "Team profiles": ("team_profiles", "season:i team:t status:t offence:n defence:n win_pct:p in_or_out:t"),
    "League stats": ("league_stats", "season:i statistic:t order:i value:n value_text:t rank_text:t change_text:t"),
    "Win correlations": ("win_correlations", "season:i statistic:t correlation:r order:i"),
    "Season leaders": ("season_leaders", "season:i statistic:t order:i best_team:t value_text:t"),
    "Record odds": ("record_odds", "after_games:i wins:t playoff_rate:p teams:i order:i"),
    "Star absence": ("star_absence", "situation:t win_rate:p expected:p team_games:i order:i"),
    "Backtest": ("backtest", "season:i games_stage:i team:t conference:t playoff_prob:p pick:i standings_pick:i made:i correct:i "
                 "standings_correct:i confident:i chance_band:p"),
    "Team facts": ("team_facts", "order:i fact:t on_first_page:i on_team_page:i"),
    "Model notes": ("model_notes", "order:i side:t topic:t note:t"),
    "Info": ("info", "season_label:t as_of:d as_of_text:t games_played:i nearest_stage:i record_games:i seasons_compared:i first_season:t "
             "tested_seasons:i tested_from:t tested_to:t"),
}
RELATIONSHIPS = [("Forecast", "team", "Team", "team", False)] + [
    (t, "team", "Team", "team", True) for t in ("Games", "Final places", "Missing players", "Team strengths")] + [
    (t, "season", "Season", "season", True) for t in ("Team profiles", "League stats", "Win correlations", "Season leaders", "Backtest")] + [
    ("Backtest", "games_stage", "Stage", "stage", True)]
SORT = {("Forecast", "date_label"): "date", ("Forecast", "week"): "date", ("Season", "choice"): "newest_first",
        ("Season", "season_label"): "season", ("Season", "short_label"): "season", ("Final places", "zone"): "zone_order", ("Stage", "stage_label"): "stage", ("Games", "date_text"): "date",
        ("Team strengths", "statistic"): "order", ("League stats", "statistic"): "order", ("Win correlations", "statistic"): "order",
        ("Season leaders", "statistic"): "order", ("Record odds", "wins"): "order", ("Star absence", "situation"): "order",
        ("Team facts", "fact"): "order", ("Model notes", "topic"): "order"}
TYPES = {"d": ("dateTime", "type date", "d mmm yyyy"), "i": ("int64", "Int64.Type", "0"), "n": ("double", "type number", "0.0"),
         "w": ("double", "type number", "0"), "r": ("double", "type number", "0.00"), "p": ("double", "type number", "0%"),
         "t": ("string", "type text", None)}
HIDDEN = {"order", "zone_order", "newest_first", "recent_week", "court_kind", "court_x", "court_y", "court_width", "on_first_page", "on_team_page"}


def nice(c):
    """season_label -> Season label"""
    return c.replace("_", " ").capitalize()


COLUMNS = {t: {nice(c.split(":")[0]): c.split(":") for c in cols.split()} for t, (_, cols) in TABLES.items()}


def bar(value, colour, width=62):
    """DAX for a small rounded bar, drawn as an SVG picture. `value` is a share from 0 to 1."""
    return f'''VAR p = {value}
VAR w = MAX ( 3, ROUND ( {width} * p, 0 ) )
RETURN
    IF (
        NOT ISBLANK ( p ),
        "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='18' viewBox='0 0 {width} 18'>"
            & "<rect y='6' width='{width}' height='7' rx='3.5' fill='%23323846'/><rect y='6' width='" & w
            & "' height='7' rx='3.5' fill='" & {colour} & "'/></svg>"
    )'''


def last_team(order):
    return f'''VAR c = [Chosen conference]
RETURN
    CALCULATE (
        SELECTEDVALUE ( Forecast[Team] ),
        ALL ( Forecast ),
        Forecast[Is latest] = 1,
        Forecast[Conference] = c,
        Forecast[Order] = {order}
    )'''


def spot(conf):
    return f'''CALCULATE ( SELECTEDVALUE ( Forecast[Team] ) & " " & SELECTEDVALUE ( Forecast[Chance text] ), Forecast[Conference] = "{conf}", Forecast[Order] = 8, Forecast[Date] = d )'''


def movers(conf):
    """The biggest rise and fall in a conference in the 7 days before the chosen date."""
    return f'''VAR d = [Shown date]
VAR teams = FILTER ( ALL ( Forecast ), Forecast[Date] = d && Forecast[Conference] = "{conf}" && NOT ISBLANK ( Forecast[Change 7 days] ) )
VAR up = TOPN ( 1, teams, Forecast[Change 7 days], DESC, Forecast[Team], ASC )
VAR down = TOPN ( 1, teams, Forecast[Change 7 days], ASC, Forecast[Team], ASC )
VAR parts =
    IF ( MAXX ( up, Forecast[Change 7 days] ) >= 0.005, MAXX ( up, Forecast[Team] ) & " " & MAXX ( up, Forecast[Change text] ) )
        & IF ( MAXX ( up, Forecast[Change 7 days] ) >= 0.005 && MINX ( down, Forecast[Change 7 days] ) <= -0.005, ",  " )
        & IF ( MINX ( down, Forecast[Change 7 days] ) <= -0.005, MAXX ( down, Forecast[Team] ) & " " & MAXX ( down, Forecast[Change text] ) )
RETURN
    IF ( ISEMPTY ( teams ), "First forecast of the season", "Biggest moves:  " & IF ( parts = "", "none", parts ) )'''


SVG_ORANGE, SVG_GRAY, SVG_BLUE = (c.replace("#", "%23") for c in (ORANGE, GRAY, BLUE))
HEAD = "Stage[Stage] IN { 20, 40, 60 }"
# Never claim 0% or 100%: the same rule as pct() in src/dashboard.py
HONEST = '=VAR p = SELECTEDMEASURE_ RETURN IF ( p > 0.995, """>99%""", IF ( p < 0.01, """<1%""", "0%" ) )'
# (name, DAX, format, folder[, data category]). A format that starts with "=" is a DAX rule.
MEASURES = [
    ("Season subtitle", 'SELECTEDVALUE ( Info[Season label] ) & " season, results up to " & SELECTEDVALUE ( Info[As of text] )', None, "Text"),
    ("Season text", "SELECTEDVALUE ( Info[Season label] )", None, "Text"),
    ("Shown date", "MAX ( Forecast[Date] )", "d mmm yyyy", "Forecast"),
    ("Chance", "AVERAGE ( Forecast[Playoff chance] )", "0%", "Forecast"),
    ("Chance bar", bar("[Chance]", f'IF ( SELECTEDVALUE ( Forecast[Forecast] ) = "In", "{SVG_ORANGE}", "{SVG_GRAY}" )', 22), None, "Pictures", "ImageUrl"),
    ("Change colour", f'''VAR c = AVERAGE ( Forecast[Change 7 days] )
RETURN
    SWITCH ( TRUE (), c >= 0.005, "{GREEN}", c <= -0.005, "{RED}", "{MUTED}" )''', None, "Colours"),
    ("Row colour", f'IF ( SELECTEDVALUE ( Forecast[Team] ) = [Chosen team], "#3B2418", "{PANEL}" )', None, "Colours"),
    ("Team name colour", f'IF ( SELECTEDVALUE ( Forecast[Forecast] ) = "In", "{INK}", "{MUTED}" )', None, "Colours"),
    ("Last spots", f'''VAR d = [Shown date]
RETURN
    "Last spot West:  " & {spot("West")} & "      |      Last spot East:  " & {spot("East")}''', None, "Text"),
    ("Movers West", movers("West"), None, "Text"),
    ("Movers East", movers("East"), None, "Text"),
    # Pop-up shown when pointing at a team in the standings
    ("Hovered team", "SELECTEDVALUE ( Forecast[Team] )", None, "Pop-up"),
    ("Hovered title", 'SELECTEDVALUE ( Forecast[Team] ) & "  " & SELECTEDVALUE ( Forecast[Chance text] )', None, "Pop-up"),
    ("Hovered subtitle", 'SELECTEDVALUE ( Forecast[Conference] ) & ", " & SELECTEDVALUE ( Forecast[Place text] ) & " on " & SELECTEDVALUE ( Forecast[Week] ) & ", record " & SELECTEDVALUE ( Forecast[Record] )', None, "Pop-up"),
    ("Hovered wins", 'FORMAT ( SELECTEDVALUE ( Forecast[Projected wins] ), "0" ) & " (" & SELECTEDVALUE ( Forecast[Likely range] ) & ")"', None, "Pop-up"),
    ("Hovered top 6", "SELECTEDVALUE ( Forecast[Top 6 text] )", None, "Pop-up"),
    ("Hovered play-in", "SELECTEDVALUE ( Forecast[Play in text] )", None, "Pop-up"),
    ("Hovered if back", "SELECTEDVALUE ( Forecast[Back text] )", None, "Pop-up"),
    ("Hovered missing", '''VAR players = LOOKUPVALUE ( Team[Players missing], Team[Team], [Hovered team] )
RETURN
    IF ( ISBLANK ( players ), "No key player missed the latest game", "Missed the latest game: " & players )''', None, "Pop-up"),
    ("Chosen team", 'SELECTEDVALUE ( Team[Team], "Thunder" )', None, "Team"),
    ("Chosen conference", "LOOKUPVALUE ( Team[Conference], Team[Team], [Chosen team] )", None, "Team"),
    ("Team subtitle", '''VAR t = [Chosen team]
VAR d = [Shown date]
VAR place = CALCULATE ( SELECTEDVALUE ( Forecast[Place text] ), ALL ( Forecast ), Forecast[Team] = t, Forecast[Date] = d )
VAR latest = CALCULATE ( MAX ( Forecast[Date] ), ALL ( Forecast ) )
RETURN
    [Chosen conference] & ", " & place & IF ( d = latest, " today", " on " & FORMAT ( d, "mmm d" ) )''', None, "Team"),
    ("Team chance", '''VAR t = [Chosen team]
VAR d = [Shown date]
RETURN
    CALCULATE ( [Chance], Forecast[Team] = t, Forecast[Date] = d )''', "0%", "Team"),
    ("Team chance shown", "[Team chance]", HONEST, "Team"),
    ("Team top 6 chance", '''VAR t = [Chosen team]
RETURN
    CALCULATE ( AVERAGE ( Forecast[Top 6 chance] ), Forecast[Team] = t )''', "0%", "Team"),
    ("Team fact", '''VAR t = [Chosen team]
VAR d = [Shown date]
VAR row_ = FILTER ( ALL ( Forecast ), Forecast[Team] = t && Forecast[Date] = d )
VAR last10 = MAXX ( row_, Forecast[Last 10 wins] )
VAR change = MAXX ( row_, Forecast[Change text] )
RETURN
    SWITCH (
        SELECTEDVALUE ( 'Team facts'[Order] ),
        1, MAXX ( row_, Forecast[Record] ),
        2, last10 & "-" & ( 10 - last10 ),
        3, ROUND ( MAXX ( row_, Forecast[Projected wins] ), 0 ) & " (" & MAXX ( row_, Forecast[Likely range] ) & ")",
        4, MAXX ( row_, Forecast[Top 6 text] ),
        5, MAXX ( row_, Forecast[Play in text] ),
        6, MAXX ( row_, Forecast[Back text] ),
        7, IF ( change = "–", "none", change & " points" ),
        8, MAXX ( row_, Forecast[Games left] ) & ""
    )''', None, "Team"),
    ("Team fact colour", f'''VAR t = [Chosen team]
VAR d = [Shown date]
VAR change = MAXX ( FILTER ( ALL ( Forecast ), Forecast[Team] = t && Forecast[Date] = d ), Forecast[Change 7 days] )
RETURN
    SWITCH (
        SELECTEDVALUE ( 'Team facts'[Order] ),
        6, "{BLUE}",
        7, SWITCH ( TRUE (), change >= 0.005, "{GREEN}", change <= -0.005, "{RED}", "{INK}" ),
        "{INK}"
    )''', None, "Colours"),
    ("Last team in", last_team(8), None, "Last spot"),
    ("First team out", last_team(9), None, "Last spot"),
    ("Last team in, chance", "VAR t = [Last team in]\nRETURN\n    CALCULATE ( [Chance], Forecast[Team] = t )", "0%", "Last spot"),
    ("First team out, chance", "VAR t = [First team out]\nRETURN\n    CALCULATE ( [Chance], Forecast[Team] = t )", "0%", "Last spot"),
    ("Last spot title", '"Fight for the last " & [Chosen conference] & " spot"', None, "Last spot"),
    ("Last spot subtitle", '"Playoff chance by week: " & [Last team in] & " (orange) and " & [First team out] & " (blue)"', None, "Last spot"),
    ("Court map", f'''VAR d = [Shown date]
VAR chosen = [Chosen team]
VAR shown = FILTER ( Forecast, Forecast[Date] = d )
VAR dots =
    CONCATENATEX (
        FILTER ( shown, Forecast[Court kind] <> "label" ),
        "<circle cx='" & Forecast[Court x] & "' cy='" & Forecast[Court y] & "' r='" & IF ( Forecast[Team] = chosen, 8, 6 ) & "' stroke='white' stroke-width='2' fill='"
            & IF ( Forecast[Forecast] = "In", "{SVG_ORANGE}", "{SVG_GRAY}" ) & "'/>"
    )
VAR labels =
    CONCATENATEX (
        FILTER ( shown, Forecast[Court kind] = "label" ),
        VAR w = Forecast[Court width]
        RETURN
            "<g transform='translate(" & ( Forecast[Court x] - ROUND ( w / 2, 0 ) ) & " " & ( Forecast[Court y] - 12 ) & ")'><rect width='" & w
                & "' height='23' rx='11.5' fill='%23101520'" & IF ( Forecast[Team] = chosen, " stroke='{SVG_ORANGE}' stroke-width='2.5'" )
                & "/><circle cx='13' cy='11.5' r='4.5' fill='" & IF ( Forecast[Forecast] = "In", "{SVG_ORANGE}", "{SVG_GRAY}" )
                & "'/><text x='" & ROUND ( w / 2 + 7, 0 ) & "' y='15.7' text-anchor='middle'>" & Forecast[Team] & " "
                & SUBSTITUTE ( Forecast[Chance text], "%", "%25" ) & "</text></g>",
        "",
        IF ( Forecast[Team] = chosen, 1, 0 )
    )
VAR west = COUNTROWS ( FILTER ( shown, Forecast[Court kind] = "top" && Forecast[Conference] = "West" ) )
VAR east = COUNTROWS ( FILTER ( shown, Forecast[Court kind] = "top" && Forecast[Conference] = "East" ) )
VAR bottom = COUNTROWS ( FILTER ( shown, Forecast[Court kind] = "bottom" ) )
VAR notes =
    IF ( west > 0, "<rect x='392' y='397' width='122' height='21' rx='7' fill='%230e1422' fill-opacity='.85'/><text x='453' y='412' text-anchor='middle'>" & west & IF ( west = 1, " team", " teams" ) & " at 95%25+</text>" )
        & IF ( east > 0, "<rect x='1086' y='397' width='122' height='21' rx='7' fill='%230e1422' fill-opacity='.85'/><text x='1147' y='412' text-anchor='middle'>" & east & IF ( east = 1, " team", " teams" ) & " at 95%25+</text>" )
        & IF ( bottom > 0, "<rect x='735' y='401' width='130' height='21' rx='7' fill='%230e1422' fill-opacity='.85'/><text x='800' y='416' text-anchor='middle'>" & bottom & IF ( bottom = 1, " team", " teams" ) & " under 5%25</text>" )
RETURN
    "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='960' height='270' viewBox='320 185 960 270' font-family='Segoe UI,sans-serif' font-size='12' font-weight='600' fill='%23F3F5F9'>"
        & dots & notes & labels & "</svg>"''', None, "Pictures", "ImageUrl"),
    # Team page
    ("Finish chance", "SUM ( 'Final places'[Probability] )", HONEST, "Team"),
    ("Finish title", '"Where will they finish in the " & [Chosen conference] & "?"', None, "Team"),
    ("Trend subtitle", '''VAR t = [Chosen team]
VAR first_ = CALCULATE ( MIN ( Forecast[Date] ), ALL ( Forecast ) )
VAR last_ = CALCULATE ( MAX ( Forecast[Date] ), ALL ( Forecast ) )
RETURN
    "From " & CALCULATE ( SELECTEDVALUE ( Forecast[Chance text] ), ALL ( Forecast ), Forecast[Team] = t, Forecast[Date] = first_ )
        & " on " & FORMAT ( first_, "mmm d" ) & " to "
        & CALCULATE ( SELECTEDVALUE ( Forecast[Chance text] ), ALL ( Forecast ), Forecast[Team] = t, Forecast[Date] = last_ ) & " now"''', None, "Team"),
    ("Won by", "CALCULATE ( SUM ( Games[Margin] ), Games[Margin] > 0 )", "+0;-0;0", "Team"),
    ("Lost by", "CALCULATE ( SUM ( Games[Margin] ), Games[Margin] < 0 )", "+0;-0;0", "Team"),
    ("Score colour", f'SWITCH ( SELECTEDVALUE ( Games[Result] ), "W", "{GREEN}", "L", "{RED}" )', None, "Colours"),
    ("Win chance bar", bar("AVERAGE ( Games[Win chance] )", f'IF ( p >= 0.5, "{SVG_ORANGE}", "{SVG_GRAY}" )', 46), None, "Pictures", "ImageUrl"),
    ("Strength bar", bar("IF ( HASONEVALUE ( 'Team strengths'[Rank] ), DIVIDE ( 31 - VALUES ( 'Team strengths'[Rank] ), 30 ) )",
                         f'''SWITCH ( SELECTEDVALUE ( 'Team strengths'[Band] ), "Top 10", "{SVG_ORANGE}", "Middle", "{SVG_BLUE}", "{SVG_GRAY}" )''', 210),
     None, "Pictures", "ImageUrl"),
    ("Missing players subtitle", '''IF ( COUNTROWS ( 'Missing players' ) > 0, "Did not play in the latest game", "No key player missed the latest game" )''', None, "Team"),
    ("Chance now and if back", '''SELECTEDVALUE ( Team[Chance now text] ) & "  →  " & SELECTEDVALUE ( Team[Chance back text] )''', None, "Team"),
    # Season in context
    ("Season choice", "SELECTEDVALUE ( Season[Season label], [Season text] )", None, "Text"),
    ("Context subtitle", '''VAR s = [Season choice]
RETURN
    s & IF ( s = [Season text], " so far, against ", " against " ) & SELECTEDVALUE ( Info[Seasons compared] ) & " other seasons"''', None, "Text"),
    ("Points scored per 100", "AVERAGE ( 'Team profiles'[Offence] )", "0.0", "Season"),
    ("Points allowed per 100", "AVERAGE ( 'Team profiles'[Defence] )", "0.0", "Season"),
    ("League average", "CALCULATE ( [Points scored per 100], ALLSELECTED ( 'Team profiles' ) )", "0.0", "Season"),
    ("Chosen season", "AVERAGE ( 'Win correlations'[Correlation] )", "0.00", "Season"),
    ("Other seasons", '''VAR s = SELECTEDVALUE ( Season[Season] )
RETURN
    CALCULATE ( AVERAGE ( 'Win correlations'[Correlation] ), ALL ( Season ), Season[Season] <> s )''', "0.00", "Season"),
    ("League value", "AVERAGE ( 'League stats'[Value] )", "0.0", "Season"),
    ("This season so far", "CALCULATE ( [League value], Season[Is current] = 1 )", "0.0", "Season"),
    ("Leaders subtitle", '"Best team in " & [Season choice] & IF ( [Season choice] = [Season text], " so far" )', None, "Text"),
    ("Made the playoffs", "AVERAGE ( 'Record odds'[Playoff rate] )", "0%", "Season"),
    ("Record title", '"What does a record after " & SELECTEDVALUE ( Info[Record games] ) & " games mean?"', None, "Text"),
    ("Change since title", '"How the game has changed since " & SELECTEDVALUE ( Info[First season] )', None, "Text"),
    # Model quality
    ("Tested subtitle", '''"Tested on " & SELECTEDVALUE ( Info[Tested seasons] ) & " past seasons, " & SELECTEDVALUE ( Info[Tested from] ) & " to " & SELECTEDVALUE ( Info[Tested to] )''', None, "Text"),
    ("Model accuracy", "AVERAGE ( Backtest[Correct] )", "0.0%", "Model"),
    ("Current top 8 accuracy", "AVERAGE ( Backtest[Standings correct] )", "0.0%", "Model"),
    ("Confident call accuracy", "CALCULATE ( [Model accuracy], Backtest[Confident] = 1 )", "0.0%", "Model"),
    ("Share of confident calls", "AVERAGE ( Backtest[Confident] )", "0%", "Model"),
    ("Accuracy at this point", "CALCULATE ( [Model accuracy], Stage[Is now] = 1 )", "0.0%", "Model"),
    ("Confident accuracy at this point", "CALCULATE ( [Confident call accuracy], Stage[Is now] = 1 )", "0.0%", "Model"),
    ("Trust subtitle", '''SELECTEDVALUE ( Info[Tested seasons] ) & " past seasons, after " & SELECTEDVALUE ( Info[Nearest stage] ) & " games"''', None, "Text"),
    ("Stage text", 'IF ( HASONEVALUE ( Stage[Stage] ), "after " & SELECTEDVALUE ( Stage[Stage] ) & " games", "at all stages" )', None, "Text"),
    ("Model card title", '"Model accuracy " & [Stage text]', None, "Text"),
    ("Baseline card title", '"Baseline " & [Stage text]', None, "Text"),
    ("Confident card note", '''"85%+ or under 15%: " & FORMAT ( [Share of confident calls], "0%" ) & " of teams"''', None, "Text"),
    ("Passes 90% after", '''VAR stages_ = CALCULATETABLE ( ADDCOLUMNS ( VALUES ( Stage[Stage] ), "@accuracy", [Model accuracy] ), REMOVEFILTERS ( Stage ) )
VAR first_ = MINX ( FILTER ( stages_, [@accuracy] >= 0.9 ), [Stage] )
RETURN
    IF ( ISBLANK ( first_ ), "Never", first_ & " games" )''', None, "Model"),
    ("Best accuracy note", '''VAR best = CALCULATE ( MAXX ( VALUES ( Stage[Stage] ), [Model accuracy] ), REMOVEFILTERS ( Stage ) )
RETURN
    IF ( best < 0.95, "At no stage does it reach 95%", "Highest at any stage: " & FORMAT ( best, "0.0%" ) )''', None, "Text"),
    ("Model", f"CALCULATE ( [Model accuracy], {HEAD} )", "0%", "Model"),
    ("Current top 8", f"CALCULATE ( [Current top 8 accuracy], {HEAD} )", "0%", "Model"),
    ("Came true", f"CALCULATE ( AVERAGE ( Backtest[Made] ), {HEAD} )", "0%", "Model"),
    ("Forecast said", f"CALCULATE ( AVERAGE ( Backtest[Playoff prob] ), {HEAD} )", "0%", "Model"),
    ("Actual win rate", "AVERAGE ( 'Star absence'[Win rate] )", "0%", "Model"),
    ("Expected win rate", "AVERAGE ( 'Star absence'[Expected] )", "0%", "Model"),
]
MEASURE = {m[0] for m in MEASURES}
DESCRIPTIONS = {
    "Season subtitle": "Heading text: the season and the date of the latest results.",
    "Season text": "The current season, for example 2026-27.",
    "Shown date": "The forecast date chosen on the first page. Other pages show the latest date.",
    "Chance": "Chance to make the playoffs, from the simulations. Meant for one team and date; otherwise an average.",
    "Chance bar": "Small bar picture of the playoff chance. Orange = forecast in, grey = forecast out.",
    "Change colour": "Green for a rise in the last 7 days, red for a fall, grey when nearly unchanged.",
    "Row colour": "Highlights the chosen team in the standings.",
    "Team name colour": "Bright for teams forecast in, muted for teams forecast out.",
    "Last spots": "The 8th most likely team in each conference: the last one forecast in.",
    "Movers West": "Largest rise and fall in playoff chance in the West in the 7 days before the chosen date.",
    "Movers East": "Largest rise and fall in playoff chance in the East in the 7 days before the chosen date.",
    "Hovered team": "The team under the pointer in the standings.",
    "Hovered title": "Pop-up heading: team and playoff chance.",
    "Hovered subtitle": "Pop-up text: conference, place, date and record.",
    "Hovered wins": "Pop-up: projected wins and the range that holds 80% of simulations.",
    "Hovered top 6": "Pop-up: chance to finish in the top 6 and skip the play-in.",
    "Hovered play-in": "Pop-up: chance to finish 7th to 10th.",
    "Hovered if back": "Pop-up: playoff chance if all missing key players returned now. Latest date only.",
    "Hovered missing": "Pop-up: key players who missed the latest game.",
    "Chosen team": "The team picked in the slicer. Thunder when nothing is picked.",
    "Chosen conference": "Conference of the chosen team.",
    "Team subtitle": "Conference and place of the chosen team on the chosen date.",
    "Team chance": "Playoff chance of the chosen team on the chosen date.",
    "Team chance shown": "The same chance, but never shown as exactly 0% or 100%.",
    "Team top 6 chance": "Chance of the chosen team to finish in the top 6.",
    "Team fact": "The value for each row of the key numbers panel.",
    "Team fact colour": "Text colour for the key numbers panel.",
    "Last team in": "Team ranked 8th by playoff chance in the chosen team's conference.",
    "First team out": "Team ranked 9th by playoff chance in the chosen team's conference.",
    "Last team in, chance": "Weekly chance of the team now holding the last spot.",
    "First team out, chance": "Weekly chance of the first team now outside.",
    "Last spot title": "Heading for the last spot chart.",
    "Last spot subtitle": "Names the two teams in the last spot chart.",
    "Court map": "Picture that places every team on the court. Closer to the hoop = better playoff chance.",
    "Finish chance": "Share of simulated seasons in which the team ends in this place.",
    "Finish title": "Heading for the final place chart.",
    "Trend subtitle": "First and latest playoff chance of the chosen team.",
    "Won by": "Point margin in games won.",
    "Lost by": "Point margin in games lost, shown below zero.",
    "Score colour": "Green for a win, red for a loss.",
    "Win chance bar": "Small bar picture of the chance to win a coming game.",
    "Strength bar": "Bar picture of the league rank: longer is better.",
    "Missing players subtitle": "Says whether any key player missed the latest game.",
    "Chance now and if back": "Playoff chance now, and if all missing key players returned.",
    "Season choice": "The season picked in the slicer, or the current one.",
    "Context subtitle": "Heading text for the season page.",
    "Points scored per 100": "Points scored per 100 possessions.",
    "Points allowed per 100": "Points allowed per 100 possessions. Lower is better.",
    "League average": "League average of points per 100 possessions. The same for offence and defence.",
    "Chosen season": "Correlation of a statistic with win% across the 30 teams in the chosen season.",
    "Other seasons": "The same correlation, averaged over all other seasons.",
    "League value": "League average of a statistic in one season.",
    "This season so far": "League average of a statistic in the current season.",
    "Leaders subtitle": "Says which season the league leaders belong to.",
    "Made the playoffs": "Share of past teams with this number of wins that made the playoffs.",
    "Record title": "Heading for the record chart, with the number of games played.",
    "Change since title": "Heading for the league trend charts, with the first season.",
    "Tested subtitle": "Number and range of the seasons the model was tested on.",
    "Model accuracy": "Share of teams the model called correctly, in or out, in the test seasons.",
    "Current top 8 accuracy": "Baseline: share of correct calls from simply picking the current top 8 in each conference.",
    "Confident call accuracy": "Accuracy when the model gave a team at least 85% or at most 15%.",
    "Share of confident calls": "Share of teams given at least 85% or at most 15%.",
    "Accuracy at this point": "Model accuracy in past seasons at the current stage of the season.",
    "Confident accuracy at this point": "Accuracy of confident calls in past seasons at the current stage of the season.",
    "Trust subtitle": "Seasons tested and the stage shown.",
    "Stage text": "Says which stage of the season is chosen.",
    "Model card title": "Heading of the model accuracy card.",
    "Baseline card title": "Heading of the baseline card.",
    "Confident card note": "What counts as confident, and how often that happens.",
    "Passes 90% after": "First stage at which overall accuracy is at least 90%.",
    "Best accuracy note": "Says whether any stage reaches 95%.",
    "Model": "Model accuracy after 20, 40 and 60 games together.",
    "Current top 8": "Baseline accuracy after 20, 40 and 60 games together.",
    "Came true": "Share of teams that made the playoffs, for each group of forecast chances.",
    "Forecast said": "Average forecast chance in each group. The dashed line in the chart.",
    "Actual win rate": "Win rate of teams with star players playing or missing.",
    "Expected win rate": "Win rate expected from team ratings alone.",
}
assert set(DESCRIPTIONS) == MEASURE, set(DESCRIPTIONS) ^ MEASURE


def gid(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "nba-playoff-forecast/" + "/".join(map(str, parts))))


def hid(*parts):
    return md5("/".join(map(str, parts)).encode()).hexdigest()[:20]


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")


def q(name):
    return name if name.isalnum() else f"'{name}'"


def platform(kind):
    return {"$schema": SCHEMA + "gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": kind, "displayName": NAME}, "config": {"version": "2.0", "logicalId": gid("platform", kind)}}


def table_tmdl(table):
    csv, _ = TABLES[table]
    cols = COLUMNS[table]
    L = [f"table {q(table)}", f"\tlineageTag: {gid(table)}", ""]
    for name, (raw, t) in cols.items():
        dt, _, fmt = TYPES[t]
        L += [f"\tcolumn {q(name)}", f"\t\tdataType: {dt}"] + (["\t\tisHidden"] if raw in HIDDEN else [])
        L += ([f"\t\tformatString: {fmt}"] if fmt else []) + [f"\t\tlineageTag: {gid(table, raw)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {name}"]
        L += ([f"\t\tsortByColumn: {q(nice(SORT[(table, raw)]))}"] if (table, raw) in SORT else []) + [""]
    names = ", ".join(f'{{"{raw}", "{name}"}}' for name, (raw, _) in cols.items())
    conv = ", ".join(f'{{"{name}", {TYPES[t][1]}}}' for name, (_, t) in cols.items())
    p = "\t" * 4
    L += [f"\tpartition {q(table)} = m", "\t\tmode: import", "\t\tsource =", f"{p}let", f'{p}    Source = LoadTable("{csv}.csv"),',
          f"{p}    Named = Table.RenameColumns(Source, {{{names}}}),",
          f'{p}    Typed = Table.TransformColumnTypes(Named, {{{conv}}}, "en-US")', f"{p}in", f"{p}    Typed", ""]
    return "\n".join(L)


def measures_tmdl():
    L = [f"table {q(MEASURE_TABLE)}", f"\tlineageTag: {gid('Measures')}", ""]
    for name, dax, fmt, folder, *cat in MEASURES:
        L += [f"\t/// {DESCRIPTIONS[name]}", f"\tmeasure '{name}' ="] + ["\t\t\t" + x for x in dax.split("\n")]
        rule = fmt and fmt.startswith("=")
        L += [f"\t\tformatString: {fmt}"] if fmt and not rule else []
        L += [f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {gid('measure', name)}"]
        L += ([f"\t\tdataCategory: {cat[0]}"] if cat else []) + [""]
        L += [f"\t\tformatStringDefinition = {fmt[1:].replace('SELECTEDMEASURE_', f'[{name}]')}", ""] if rule else []
    L += ["\tcolumn Column", "\t\tdataType: string", "\t\tisHidden", f"\t\tlineageTag: {gid('Measures', 'c')}", "\t\tsummarizeBy: none",
          "\t\tsourceColumn: Column", "", f"\tpartition {q(MEASURE_TABLE)} = m", "\t\tmode: import", "\t\tsource = #table(type table [Column = text], {})", ""]
    return "\n".join(L)


def build_model():
    shutil.rmtree(SM, ignore_errors=True)
    d = SM / "definition"
    write(SM / ".platform", platform("SemanticModel"))
    write(SM / "definition.pbism", {"version": "4.0", "settings": {}})
    write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1606\n")
    order = json.dumps(["DataSource", "LoadTable", *TABLES, MEASURE_TABLE])
    write(d / "model.tmdl", "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tdiscourageImplicitMeasures\n"
          "\tsourceQueryCulture: en-US\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
          f"annotation PBI_QueryOrder = {order}\n\nannotation __PBI_TimeIntelligenceEnabled = 0\n\n"
          + "\n".join(f"ref table {q(t)}" for t in [MEASURE_TABLE, *TABLES]) + "\n")
    read = 'File.Contents(DataSource & "\\" & file)' if LOCAL else "Web.Contents(DataSource, [RelativePath = file])"
    p = "\t\t"
    write(d / "expressions.tmdl", f'expression DataSource = "{SOURCE}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
          f"\tlineageTag: {gid('DataSource')}\n\n\tannotation PBI_ResultType = Text\n\nexpression LoadTable =\n"
          f"{p}(file as text) =>\n{p}let\n{p}    Source = Csv.Document({read}, [Delimiter=\",\", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),\n"
          f"{p}    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),\n"
          f"{p}    Blanks = Table.ReplaceValue(Headers, \"\", null, Replacer.ReplaceValue, Table.ColumnNames(Headers))\n{p}in\n{p}    Blanks\n"
          f"\tlineageTag: {gid('LoadTable')}\n\n\tannotation PBI_ResultType = Function\n")
    write(d / "relationships.tmdl", "\n".join(
        f"relationship {gid('rel', *r)}\n" + ("" if r[4] else "\tisActive: false\n")
        + f"\tfromColumn: {q(r[0])}.{q(nice(r[1]))}\n\ttoColumn: {q(r[2])}.{q(nice(r[3]))}\n" for r in RELATIONSHIPS))
    write(d / "tables" / "Measures.tmdl", measures_tmdl())
    for t in TABLES:
        write(d / "tables" / f"{t}.tmdl", table_tmdl(t))


# ------------------------------------------------------------------ report helpers
def lit(v):
    s = "true" if v is True else "false" if v is False else f"{v}L" if isinstance(v, int) else f"{v}D" if isinstance(v, float) else "'" + v.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def num(v):
    return {"expr": {"Literal": {"Value": f"{v}D"}}}


def fill(c):
    """A colour, or the name of a measure that returns one."""
    return {"solid": {"color": {"expr": field(c)} if c in MEASURE else lit(c)}}


def field(ref):
    """A measure name, or 'Table.Column'."""
    if ref in MEASURE:
        return {"Measure": {"Expression": {"SourceRef": {"Entity": MEASURE_TABLE}}, "Property": ref}}
    t, c = ref.split(".")
    assert c in COLUMNS[t], ref
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}


def ref_of(ref):
    return f"{MEASURE_TABLE}.{ref}" if ref in MEASURE else ref


def proj(ref, label=None):
    return {"field": field(ref), "queryRef": ref_of(ref), "nativeQueryRef": ref.split(".")[-1] if ref not in MEASURE else ref,
            **({"displayName": label} if label else {})}


def words(v):
    """Static text, or a measure that returns text."""
    return {"expr": field(v)} if v in MEASURE else lit(v)


def where(ref, op, value):
    t, c = ref.split(".")
    col = {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": c}}
    v = {"Literal": {"Value": f"'{value}'" if isinstance(value, str) else f"{value}L"}}
    compare = lambda kind, right: {"Comparison": {"ComparisonKind": kind, "Left": col, "Right": right}}
    zero = {"Literal": {"Value": "0L"}}
    cond = {"=": {"In": {"Expressions": [col], "Values": [[v]]}}, ">": compare(1, v),
            "1 to": {"And": {"Left": compare(1, zero), "Right": compare(4, v)}}}[op]      # "1 to" also leaves out blanks
    return {"Version": 2, "From": [{"Name": "t", "Entity": t, "Type": 0}], "Where": [{"Condition": cond}]}


def visual(kind, box, roles=None, objects=None, title=None, subtitle=None, sort=None, filters=(), pad=(0, 0, 0, 0), alt=None,
           title_size=10.5, extra=None, sync=None, key=None):
    v = {"visualType": kind}
    if roles:
        v["query"] = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
        if sort:
            v["query"]["sortDefinition"] = {"sort": [{"field": field(sort[0]), "direction": sort[1]}], "isDefaultSort": False}
    if objects:
        v["objects"] = {k: [p if "properties" in p else {"properties": p} for p in (o if isinstance(o, list) else [o])] for k, o in objects.items()}
    head = {"title": {"show": lit(bool(title))}, "background": {"show": lit(False)}, "border": {"show": lit(False)},
            "visualHeader": {"show": lit(False)}, "padding": dict(zip(("top", "right", "bottom", "left"), map(num, pad)))}
    if title:
        head["title"] |= {"text": words(title), "fontColor": fill(INK), "fontSize": num(title_size), "fontFamily": lit(SEMI), "titleWrap": lit(True)}
    if subtitle:
        head["subTitle"] = {"show": lit(True), "text": words(subtitle), "fontColor": fill(MUTED), "fontSize": num(9), "fontFamily": lit(SANS), "titleWrap": lit(True)}
    if alt:
        head["general"] = {"altText": lit(alt)}
    v["visualContainerObjects"] = {k: [{"properties": p}] for k, p in {**head, **(extra or {})}.items()}
    if sync:
        v["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
    v["drillFilterOtherVisuals"] = True
    d = {"box": box, "visual": v, "key": key}
    if filters:
        d["filterConfig"] = {"filters": [{"name": hid(*f), "field": field(f[0]), "type": "Categorical" if f[1] == "=" else "Advanced",
                                          "filter": where(*f)} for f in filters]}
    return d


def text(box, *paragraphs, align="left"):
    """paragraphs: lists of (text, size, colour, bold)"""
    runs = lambda p: [{"value": t, "textStyle": {"fontFamily": SEMI if b else SANS, "fontSize": f"{s}pt", "color": c}} for t, s, c, b in p]
    return visual("textbox", box, objects={"general": {"paragraphs": [{"textRuns": runs(p), "horizontalTextAlignment": align} for p in paragraphs]}})


def card(x, middle, w, measure, size, colour=INK, align="left", bold=True, wrap=False, h=None, alt=None):
    """One measure as text, centred on the height `middle`. Dynamic headings use this too."""
    h = h or round(size * 1.6 + 16)
    box = (x, middle - h // 2 - 5, w, h)
    off = lambda: {"properties": {"show": lit(False)}, "selector": {"id": "default"}}
    return visual("cardVisual", box, {"Data": [proj(measure)]}, {
        "value": {"properties": {"show": lit(True), "fontSize": num(size), "fontColor": fill(colour), "fontFamily": lit(SEMI if bold else SANS),
                                 "horizontalAlignment": lit(align), "labelDisplayUnits": lit(1), "textWrap": lit(wrap)}, "selector": {"id": "default"}},
        "label": off(), "outline": off(), "fillCustom": off(), "accentBar": off(),
        "layout": {"properties": {"paddingUniform": lit(0), "cellPadding": lit(0)}, "selector": {"id": "default"}},
        "padding": {"properties": {"paddingUniform": lit(0)}, "selector": {"id": "default"}}}, alt=alt or measure)


def cell_colour(prop, column, measure):
    return {"properties": {prop: fill(measure)}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": ref_of(column)}}


def table(box, columns, sort, filters=(), title=None, subtitle=None, colours=(), header=True, size=9, row=3, image=(18, 18), lines=True, key=None, alt=None, wrap=False, pad=(0, 0, 0, 0), popup=False):
    """columns: (field, heading, width, alignment, colour or None)"""
    fmt = [{"properties": {"alignment": lit(a), "styleHeader": lit(True), "styleValues": lit(True), **({"fontColor": fill(c)} if c else {})},
            "selector": {"metadata": ref_of(f)}} for f, _, _, a, c in columns]
    head = {"fontColor": fill(MUTED if header else PANEL), "backColor": fill(PANEL), "fontSize": num(8 if header else 1), "fontFamily": lit(SANS),
            "autoSizeColumnWidth": lit(False), "columnAdjustment": lit("fixedWidth"), "wordWrap": lit(False), "outlineStyle": num(0)}
    return visual("tableEx", box, {"Values": [proj(f, h or " ") for f, h, *_ in columns]}, {
        "columnHeaders": head, "total": {"totals": lit(False)}, "columnFormatting": fmt,
        "columnWidth": [{"properties": {"value": num(w)}, "selector": {"metadata": ref_of(f)}} for f, _, w, *_ in columns],
        "grid": {"gridVertical": lit(False), "gridHorizontal": lit(lines), "gridHorizontalColor": fill(LINE), "gridHorizontalWeight": num(1),
                 "rowPadding": num(row), "outlineColor": fill(LINE), "outlineWeight": num(1), "imageHeight": num(image[1]), "imageWidth": num(image[0])},
        "values": [{"properties": {"fontColorPrimary": fill(INK), "fontColorSecondary": fill(INK), "backColorPrimary": fill(PANEL), "backColorSecondary": fill(PANEL),
                                   "fontSize": num(size), "fontFamily": lit(SANS), "wordWrap": lit(wrap), "outlineStyle": num(0)}}]
        + [cell_colour(p, f, m) for p, f, m in colours]}, title, subtitle, sort, filters, key=key, alt=alt, pad=pad,
        extra={"stylePreset": {"name": lit("None")}, **({"visualTooltip": {"show": lit(True), "type": lit("Canvas"), "section": lit(POPUP)}} if popup else {})})


def axis(**k):
    base = {"labelColor": fill(MUTED), "fontSize": num(9), "fontFamily": lit(SANS), "showAxisTitle": lit(False)}
    return {**base, **k}


GRID = {"gridlineShow": lit(True), "gridlineColor": fill(LINE), "gridlineStyle": lit("solid"), "gridlineThickness": num(1)}
NOGRID = {"gridlineShow": lit(False)}


def axis_title(t):
    return {"showAxisTitle": lit(True), "titleText": lit(t), "titleColor": fill(MUTED), "titleFontSize": num(9), "titleFontFamily": lit(SANS)}


def series(measure, colour):
    return {"properties": {"fill": fill(colour)}, "selector": {"metadata": ref_of(measure)}}


def legend(show=True, position="TopRight"):
    return {"show": lit(show), "position": lit(position), "showTitle": lit(False), "labelColor": fill(MUTED), "fontSize": num(9), "fontFamily": lit(SANS)}


def lines(box, category, measures, y=(0, 1), title=None, subtitle=None, end_labels=True, filters=(), x=None, yaxis=None, width=2.4, marker=5, legend_=False, styles=(), key=None, alt=None, title_size_=10.5):
    ends = {"show": lit(True), "seriesMatchColor": lit(False), "seriesColor": fill(INK), "textSize": num(9), "seriesPosition": lit("Right"), "seriesFontFamily": lit(SANS)}
    y_ = {} if y is None else {"start": num(y[0]), "end": num(y[1])}
    return visual("lineChart", box, {"Category": [proj(category)], "Y": [proj(m, n) for m, n, _ in measures]}, {
        "dataPoint": [series(m, c) for m, _, c in measures], "categoryAxis": axis(**NOGRID, **(x or {})), "valueAxis": axis(**GRID, **y_, **(yaxis or {})),
        "lineStyles": [{"properties": {"strokeWidth": num(width), "showMarker": lit(marker > 0), "markerShape": lit("circle"), "markerSize": num(max(marker, 1))}}, *styles],
        "legend": legend(legend_), "seriesLabels": ends if end_labels else {"show": lit(False)}, "labels": {"show": lit(False)}},
        title, subtitle, (category, "Ascending"), filters, key=key, alt=alt, title_size=title_size_)


def dropdown(box, ref, default=None, sync=None, filters=(), key=None, alt=None):
    o = {"data": {"mode": lit("Dropdown")}, "header": {"show": lit(False)}, "selection": {"singleSelect": lit(True), "strictSingleSelect": lit(default is not None)},
         "items": {"fontColor": fill(INK), "background": fill(PANEL), "textSize": num(10), "fontFamily": lit(SEMI)}}
    if default is not None:
        o["general"] = {"filter": {"filter": where(ref, "=", default)}}
    return visual("slicer", box, {"Values": [proj(ref)]}, o, sync=sync, filters=filters, key=key, alt=alt)


def state(name, **p):
    return {"properties": p, "selector": {"id": name}}


def navigation():
    hover = "hover"
    return visual("pageNavigator", (545, 24, 510, 34), objects={
        "layout": {"orientation": num(0), "rowCount": lit(1), "columnCount": lit(4), "cellPadding": lit(4)},
        "shape": [state("default", tileShape=lit("rectangleRoundedByPixel"), rectangleRoundedCurve=lit(10))],
        "fill": [{"show": lit(True)}, state("default", fillColor=fill(PANEL), transparency=num(0)), state(hover, fillColor=fill("#232A38"), transparency=num(0)),
                 state("selected", fillColor=fill(ORANGE), transparency=num(0))],
        "outline": [{"show": lit(False)}],
        "text": [{"show": lit(True)}, *[state(s, fontColor=fill(c), fontSize=num(10), fontFamily=lit(SEMI), bold=lit(False))
                                      for s, c in (("default", MUTED), (hover, INK), ("selected", "#FFFFFF"))]]}, alt="Page navigation")


def header(title, subtitle):
    return [text((102, 15, 268, 32), [(title, 16, INK, True)]), card(106, 55, 264, subtitle, 9, MUTED, bold=False), navigation()]      # the NBA logo is part of the background


def season_chip():
    return [text((1250, 29, 60, 26), [("Season", 9, MUTED, False)]), card(1302, 38, 78, "Season text", 10.5)]


# ------------------------------------------------------------------ pages
def standings(conf, x):
    f = "Forecast."
    cols = [(f + "Order", "#", 24, "Left", MUTED), (f + "Team", "Team", 81, "Left", None), (f + "Record", "W-L", 41, "Left", MUTED),
            (f + "Projected wins", "Proj", 29, "Right", MUTED), ("Chance bar", "", 32, "Center", None), (f + "Chance text", "Chance", 47, "Right", None),
            (f + "Change text", "7d", 32, "Right", None)]
    tint = [("backColor", c[0], "Row colour") for c in cols] + [("fontColor", f + "Team", "Team name colour"), ("fontColor", f + "Change text", "Change colour")]
    return table((x + 3, 90, 295, 398), cols, (f + "Order", "Ascending"), [(f + "Conference", "=", conf)], conf, colours=tint, size=8.5, row=3, image=(22, 16), lines=False, key=conf,
                 alt=f"{conf} standings by playoff chance", pad=(4, 0, 0, 3), popup=True)


def facts(box, page):
    return table(box, [("Team facts.Fact", "", 176, "Left", MUTED), ("Team fact", "", 92, "Right", None)], ("Team facts.Fact", "Ascending"),
                 [(f"Team facts.{page}", "=", 1)], colours=[("fontColor", "Team fact", "Team fact colour")], header=False, size=9.5, row=5, alt="Key numbers for the chosen team")


def gauge(box, title="Chosen team", subtitle="Team subtitle"):
    return visual("gauge", box, {"Y": [proj("Team chance shown", "Playoff chance")]}, {
        "axis": {"min": num(0), "max": num(1)}, "dataPoint": {"fill": fill(ORANGE), "target": fill(INK)}, "labels": {"show": lit(False)},
        "target": {"show": lit(False)}, "calloutValue": {"show": lit(True), "color": fill(INK), "fontFamily": lit(SEMI)}},
        title, subtitle, title_size=13, alt="Playoff chance of the chosen team")


def page_playoff_picture():
    v = header("NBA Playoff Forecast", "Season subtitle") + season_chip() + [
        text((1408, 29, 50, 26), [("Team", 9, MUTED, False)]), dropdown((1444, 17, 132, 48), "Team.Team", "Thunder", "Team", key="team", alt="Choose a team"),
        text((580, 98, 440, 24), [("Closer to the hoop = better playoff chance    ", 9, MUTED, False), ("●", 9, ORANGE, True), (" Forecast in    ", 9, MUTED, False),
                                  ("●", 9, GRAY, True), (" Forecast out", 9, MUTED, False)], align="center"),
        card(520, 151, 560, "Last spots", 9.5, "#FFD2B8", "center"),
        visual("image", (320, 185, 960, 270), objects={"image": {"sourceType": lit("imageData"), "sourceField": {"expr": field("Court map")}, "fit": lit("Fit")}},
               alt="Every team on the court: closer to the hoop means a better playoff chance", key="court"),
        standings("West", 20), standings("East", 1280), card(30, 507, 276, "Movers West", 9, MUTED, bold=False, wrap=True, h=36), card(1290, 507, 276, "Movers East", 9, MUTED, bold=False, wrap=True, h=36),
        text((526, 514, 80, 24), [("Forecast on", 9, MUTED, True)]),
        visual("advancedSlicerVisual", (604, 508, 478, 34), {"Values": [proj("Forecast.Date label")]}, {
            "layout": {"rowCount": lit(1), "columnCount": lit(8), "orientation": num(0), "cellPadding": lit(2)},
            "shapeCustomRectangle": [state("default", tileShape=lit("rectangleRoundedByPixel"), rectangleRoundedCurve=lit(10))],
            "fillCustom": [state("default", show=lit(True), fillColor=fill(PANEL), transparency=num(0)), state("selection:selected", show=lit(True), fillColor=fill(ORANGE), transparency=num(0))],
            "outline": [state("default", show=lit(False)), state("selection:selected", show=lit(False))],
            "value": [state("default", fontColor=fill(MUTED), fontSize=num(9.5), fontFamily=lit(SEMI), horizontalAlignment=lit("center")),
                      state("selection:selected", fontColor=fill("#FFFFFF"), fontSize=num(9.5), fontFamily=lit(SEMI), horizontalAlignment=lit("center"))],
            "padding": [state("default", paddingSelection=lit("Custom"), topMargin=lit(2), bottomMargin=lit(2), leftMargin=lit(2), rightMargin=lit(2))], "selection": {"strictSingleSelect": lit(True), "singleSelect": lit(True)},
            "general": {"filter": {"filter": where("Forecast.Date label", "=", "Latest")}}},
            sort=("Forecast.Date label", "Ascending"), filters=[("Forecast.Recent week", "=", 1)], key="date", alt="Choose the forecast date"),
        table((26, 552, 290, 322), [("Team.Team", "Team", 84, "Left", None), ("Team.Players missing", "Out", 116, "Left", MUTED),
                                    ("Team.Chance now text", "Now", 38, "Right", None), ("Team.Chance back text", "If back", 44, "Right", BLUE)],
              ("Team.Gain rank", "Ascending"), [("Team.Gain rank", "1 to", 6)], "Key players missing", "Missed the latest game; biggest effect first", row=8, wrap=True, key="missing", pad=(4, 0, 0, 6),
              alt="Teams that would gain most if their missing players came back"),
        lines((348, 568, 584, 304), "Forecast.Week", [("Last team in, chance", "Last team in", ORANGE), ("First team out, chance", "First team out", BLUE)],
              title="Last spot title", subtitle="Last spot subtitle", key="fight", alt="Weekly playoff chance of the two teams around the last spot"),
        gauge((970, 568, 282, 172)), facts((970, 742, 282, 132), "On first page"),
        card(1294, 619, 130, "Accuracy at this point", 22), card(1424, 619, 140, "Confident accuracy at this point", 22),
        text((1291, 552, 280, 24), [("Can you trust the model?", 10.5, INK, True)]), card(1294, 584, 270, "Trust subtitle", 9, MUTED, bold=False),
        text((1291, 641, 130, 22), [("all calls", 9, MUTED, False)]), text((1421, 641, 140, 22), [("confident calls", 9, MUTED, False)]),
        lines((1290, 668, 280, 204), "Stage.Stage", [("Current top 8 accuracy", "Current top 8", GRAY), ("Model accuracy", "Model", ORANGE), ("Accuracy at this point", "Now", INK)], (.65, 1),
              "Accuracy by games played", end_labels=False, legend_=True, marker=0, x={"axisType": lit("Categorical")}, title_size_=9,
              styles=[{"properties": {"showMarker": lit(True), "markerSize": num(9)}, "selector": {"metadata": f"{MEASURE_TABLE}.Accuracy at this point"}}], key="trust",
              alt="Model accuracy against picking the current top 8, by games played")]
    apart = {"team": ["missing"], "date": ["fight", "missing", "trust"]}
    for s in ("West", "East", "missing", "fight", "trust"):
        apart[s] = [t for t in ("West", "East", "missing", "fight", "trust", "court") if t != s]
    return v, apart


def league_line(x, statistic, title, key):
    return lines((x, 640, 226, 226), "Season.Season", [("League value", "League", GRAY), ("This season so far", "This season", ORANGE)], None, title, end_labels=False, marker=0, title_size_=9.5,
                 filters=[("League stats.Statistic", "=", statistic)], x={"axisType": lit("Scalar"), "start": num(2003)},
                 styles=[{"properties": {"showMarker": lit(True), "markerSize": num(10)}, "selector": {"metadata": f"{MEASURE_TABLE}.This season so far"}}], key=key, alt=f"{title}, every season")


def page_eda():
    group = lambda v, c: {"properties": {"fill": fill(c)}, "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": field("Team profiles.Status"),
                                                                                                             "Right": {"Literal": {"Value": f"'{v}'"}}}}}]}}
    average = lambda m, n: [{"properties": {"show": lit(True), "value": {"expr": field(m)}, "lineColor": fill(MUTED), "transparency": num(35), "style": lit("dashed"), "width": num(1),
                                            "position": lit("back"), "displayName": lit(n), "dataLabelShow": lit(False)}, "selector": {"id": "1"}}]
    v = header("Season in Context", "Context subtitle") + [
        text((1386, 29, 60, 26), [("Season", 9, MUTED, False)]), dropdown((1438, 17, 138, 48), "Season.Choice", "This season", key="season", alt="Choose a season"),
        table((26, 94, 300, 478), [("League stats.Statistic", "Statistic", 118, "Left", None), ("League stats.Value text", "Level", 50, "Right", None), ("League stats.Change text", "Change", 50, "Right", MUTED),
                                     ("League stats.Rank text", "Highest", 70, "Right", MUTED)],
              ("League stats.Statistic", "Ascending"), title="The league that season", subtitle="Change = against the season before", size=9.5, row=13, wrap=True, pad=(4, 0, 0, 6),
              alt="League averages for the chosen season"),
        visual("scatterChart", (354, 94, 628, 476), {"Category": [proj("Team profiles.Team")], "Series": [proj("Team profiles.Status")], "X": [proj("Points scored per 100")], "Y": [proj("Points allowed per 100")]}, {
            "dataPoint": [group("Forecast in", ORANGE), group("Made the playoffs", ORANGE), group("Forecast out", GRAY), group("Missed the playoffs", GRAY)],
            "categoryAxis": axis(**GRID, **axis_title("Points scored per 100 possessions")), "valueAxis": axis(**GRID, **axis_title("Points allowed per 100 (fewer is better, so higher)"), invertAxis=lit(True)),
            "categoryLabels": {"show": lit(True), "color": fill(INK), "fontSize": num(9), "fontFamily": lit(SANS), "enableBackground": lit(False)},
            "bubbles": {"bubbleSize": lit(-14)}, "legend": legend(True), "xAxisReferenceLine": average("League average", "League average"),
            "y1AxisReferenceLine": average("League average", "League average")}, "Every team: offence and defence", "Top right = good at both ends. Dashed lines = league average.", pad=(4, 4, 2, 6),
            alt="Offence against defence for every team in the chosen season"),
        visual("clusteredBarChart", (1014, 94, 280, 476), {"Category": [proj("Win correlations.Statistic")], "Y": [proj("Other seasons"), proj("Chosen season")]}, {
            "dataPoint": [series("Other seasons", GRAY), series("Chosen season", ORANGE)], "categoryAxis": axis(innerPadding=lit(35), maxMarginFactor=lit(50)) | {"labelColor": fill(INK)},
            "valueAxis": axis(**GRID, show=lit(True)), "legend": legend(True, "Top"), "labels": {"show": lit(False)}}, "What goes with winning?", "Correlation with win%",
            ("Win correlations.Statistic", "Ascending"), pad=(4, 0, 2, 6), alt="Correlation of each statistic with winning"),
        table((1308, 94, 266, 478), [("Season leaders.Statistic", "Statistic", 116, "Left", None), ("Season leaders.Best team", "Team", 88, "Left", ORANGE), ("Season leaders.Value text", "Level", 50, "Right", None)],
              ("Season leaders.Statistic", "Ascending"), title="Who leads the league?", subtitle="Leaders subtitle", size=9.5, row=8, wrap=True, pad=(4, 0, 0, 6), alt="Best team in eight statistics for the chosen season"),
        card(34, 617, 600, "Change since title", 10.5), text((780, 604, 200, 24), [("●", 9, ORANGE, True), (" This season so far", 9, MUTED, False)], align="right"),
        league_line(30, "Shots taken from three", "Shots from three, %", "l1"), league_line(268, "Points per 100 possessions", "Points per 100 possessions", "l2"),
        league_line(506, "Offensive rebounds", "Offensive rebounds, %", "l3"), league_line(744, "Home wins", "Home wins, %", "l4"),
        visual("clusteredColumnChart", (1014, 602, 558, 270), {"Category": [proj("Record odds.Wins")], "Y": [proj("Made the playoffs")]}, {
            "dataPoint": [{"defaultColor": fill(BLUE), "fill": fill(BLUE)}], "categoryAxis": axis(**NOGRID, **axis_title("Wins at that point"), innerPadding=lit(25)), "valueAxis": axis(show=lit(False), **NOGRID, start=num(0), end=num(1.1)),
            "legend": legend(False), "labels": {"show": lit(True), "labelPosition": lit("OutsideEnd"), "color": fill(INK), "fontSize": num(9.5), "fontFamily": lit(SEMI)}},
            "Record title", "Share of teams that made the playoffs, by wins, since 2004-05", ("Record odds.Wins", "Ascending"), pad=(4, 4, 2, 6), alt="Share of teams that made the playoffs, by wins")]
    return v, {"season": ["l1", "l2", "l3", "l4"]}


def page_team():
    zone = lambda v, c: {"properties": {"fill": fill(c)}, "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": field("Final places.Zone"),
                                                                                                            "Right": {"Literal": {"Value": f"'{v}'"}}}}}]}}
    v = header("Team Trend", "Season subtitle") + season_chip() + [
        text((1408, 29, 50, 26), [("Team", 9, MUTED, False)]), dropdown((1444, 17, 132, 48), "Team.Team", "Thunder", "Team", key="team", alt="Choose a team"),
        gauge((30, 94, 270, 190)), facts((30, 288, 270, 244), "On team page"),
        lines((334, 94, 634, 272), "Forecast.Week", [("Team chance", "Playoffs", ORANGE), ("Team top 6 chance", "Top 6", BLUE)], title="Chance by week", subtitle="Trend subtitle", alt="Weekly playoff and top 6 chance"),
        visual("columnChart", (334, 396, 634, 250), {"Category": [proj("Final places.Place")], "Series": [proj("Final places.Zone")], "Y": [proj("Finish chance")]}, {
            "dataPoint": [zone("Straight into the playoffs", ORANGE), zone("Play-in", BLUE), zone("Season over", GRAY)], "categoryAxis": axis(**NOGRID, axisType=lit("Categorical"), innerPadding=lit(20)),
            "valueAxis": axis(show=lit(False), **NOGRID), "legend": legend(True), "labels": {"show": lit(False)},
            "totals": {"show": lit(True), "color": fill(INK), "fontSize": num(9)}},
            "Finish title", "Share of 20,000 simulated seasons, by final place", ("Final places.Place", "Ascending"), alt="Chance of each final place"),
        visual("columnChart", (334, 676, 634, 198), {"Category": [proj("Games.Game")], "Y": [proj("Won by"), proj("Lost by")]}, {
            "dataPoint": [series("Won by", ORANGE), series("Lost by", GRAY)], "categoryAxis": axis(show=lit(False), **NOGRID, axisType=lit("Scalar"), innerPadding=lit(20)), "valueAxis": axis(**GRID),
            "legend": legend(True), "labels": {"show": lit(False)}}, "Point margin, every game this season", None, ("Games.Game", "Ascending"), [("Games.Games ago", ">", 0)], alt="Point margin of every game this season"),
        table((998, 94, 576, 438), [("Team strengths.Statistic", "", 176, "Left", None), ("Strength bar", "", 232, "Left", None), ("Team strengths.Value", "", 60, "Right", MUTED), ("Team strengths.Rank text", "", 60, "Right", None)],
              ("Team strengths.Statistic", "Ascending"), title="Strengths and weaknesses", subtitle="League rank out of 30; a longer bar is better. Orange = top 10, blue = middle, grey = bottom 10.", header=False, size=10, row=11, image=(210, 18), pad=(4, 0, 0, 6),
              alt="League rank of the team in eight statistics"),
        table((26, 562, 280, 206), [("Missing players.Player", "Player", 126, "Left", None), ("Missing players.Last played text", "Last played", 76, "Left", MUTED), ("Missing players.Games missed", "In a row", 56, "Right", None)],
              ("Missing players.Games missed", "Descending"), title="Key players missing", subtitle="Missing players subtitle", size=9.5, row=6, wrap=True, pad=(4, 0, 0, 6), alt="Key players who missed the latest game"),
        text((31, 768, 260, 22), [("Playoff chance now, and if they came back", 9, MUTED, False)]), card(34, 808, 260, "Chance now and if back", 22),
        text((31, 834, 262, 40), [("Based on who played. The reason and the return date are not in the data.", 8.5, MUTED, False)]),
        table((998, 562, 276, 312), [("Games.Date text", "", 54, "Left", MUTED), ("Games.Opponent", "", 122, "Left", None), ("Games.Score", "", 84, "Right", None)], ("Games.Date text", "Descending"),
              [("Games.Games ago", "1 to", 8)], "Last 8 games", colours=[("fontColor", "Games.Score", "Score colour")], header=False, size=9.5, row=6, pad=(4, 0, 0, 6), alt="Results of the last 8 games"),
        table((1300, 562, 276, 312), [("Games.Date text", "", 52, "Left", MUTED), ("Games.Opponent", "", 116, "Left", None), ("Win chance bar", "", 56, "Left", None), ("Games.Win chance text", "", 40, "Right", None)],
              ("Games.Date text", "Ascending"), [("Games.Games ahead", "1 to", 8)], "Next 8 games: chance to win", header=False, size=9.5, row=6, image=(46, 18), pad=(4, 0, 0, 6), alt="Chance to win each of the next 8 games")]
    return v, {}


def kpi(x, title, measure, note):
    line = lambda t, middle: card(x + 14, middle, 350, t, 9, MUTED, bold=False, h=26) if t in MEASURE else text((x + 11, middle - 7, 350, 24), [(t, 9, MUTED, False)])
    return [line(title, 105), card(x + 14, 138, 350, measure, 27), line(note, 181)]


def page_model():
    v = header("How Good Is the Model?", "Tested subtitle") + [
        text((1208, 29, 60, 26), [("Season", 9, MUTED, False)]), dropdown((1258, 17, 132, 48), "Season.Season label", filters=[("Season.Is tested", "=", 1)], key="season", alt="Choose a tested season"),
        text((1420, 29, 80, 26), [("Played", 9, MUTED, False)]), dropdown((1466, 17, 110, 48), "Stage.Stage label", "Now", key="stage", alt="Choose the number of games played")]
    v += kpi(20, "Model card title", "Model accuracy", "All 30 teams, in or out") + kpi(414, "Baseline card title", "Current top 8 accuracy", "Simply picking the current top 8")
    v += kpi(808, "Accuracy of confident calls", "Confident call accuracy", "Confident card note") + kpi(1202, "Overall accuracy passes 90% after", "Passes 90% after", "Best accuracy note")
    steps = [("Collect", "Latest results and schedule, from ESPN data"), ("Rate every team", "Elo rating, allowing for who was missing"), ("Play the season 20,000 times", "Real opponents, home court, rest, absences"),
             ("Count", "How often each team reaches the playoffs"), ("Pick", "The 8 most likely teams per conference")]
    v += [
        lines((30, 222, 762, 358), "Stage.Stage", [("Confident call accuracy", "Confident calls", BLUE), ("Current top 8 accuracy", "Current top 8", GRAY), ("Model accuracy", "Model, all calls", ORANGE), ("Accuracy at this point", "Now", INK)],
              (.65, 1), "Accuracy by stage of the season", "The model helps most early on", end_labels=False, legend_=True, x={"axisType": lit("Categorical"), **axis_title("Games played")}, key="stages",
              styles=[{"properties": {"showMarker": lit(True), "markerSize": num(11)}, "selector": {"metadata": f"{MEASURE_TABLE}.Accuracy at this point"}}], alt="Accuracy by games played"),
        lines((828, 222, 382, 358), "Backtest.Chance band", [("Forecast said", "Perfect", GRAY), ("Came true", "Came true", ORANGE)], (0, 1), "Do the percentages come true?", "The closer to the dashed line, the more honest the odds", end_labels=False,
              x={"axisType": lit("Scalar"), "start": num(0), "end": num(1), **axis_title("Forecast chance")}, key="honest",
              styles=[{"properties": {"lineStyle": lit("dashed"), "showMarker": lit(False)}, "selector": {"metadata": f"{MEASURE_TABLE}.Forecast said"}}], alt="Forecast chance against how often it came true"),
        text((1249, 222, 300, 26), [("How it works", 10.5, INK, True)]),
        *[text((1286, 258 + 62 * i, 286, 46), [(a, 10, INK, True)], [(b, 9, MUTED, False)]) for i, (a, b) in enumerate(steps)],
        lines((30, 612, 582, 260), "Season.Short label", [("Current top 8", "Current top 8", GRAY), ("Model", "Model", ORANGE)], (.7, 1), "Accuracy season by season", "After 20, 40 and 60 games together", end_labels=False,
              legend_=True, marker=9, width=1.2, key="seasons", filters=[("Season.Is tested", "=", 1)], alt="Accuracy in every tested season"),
        visual("clusteredColumnChart", (648, 612, 380, 260), {"Category": [proj("Star absence.Situation")], "Y": [proj("Expected win rate", "Expected"), proj("Actual win rate", "Actual")]}, {
            "dataPoint": [series("Expected win rate", GRAY), series("Actual win rate", ORANGE)], "categoryAxis": axis(**NOGRID, innerPadding=lit(35)), "valueAxis": axis(show=lit(False), **NOGRID, start=num(0), end=num(.65)),
            "legend": legend(True), "labels": {"show": lit(True), "labelPosition": lit("OutsideEnd"), "color": fill(INK), "fontSize": num(9.5), "fontFamily": lit(SEMI)}},
            "Why missing stars are in the model", "Win rate of teams with a top-30 player", ("Star absence.Situation", "Ascending"), alt="Win rate with and without star players")]
    for x, side, title in ((1064, "Trust", "What to trust"), (1326, "Careful", "What to be careful with")):
        v.append(table((x, 612, 246, 260), [("Model notes.Topic", "", 84, "Left", None), ("Model notes.Note", "", 156, "Left", MUTED)], ("Model notes.Topic", "Ascending"), [("Model notes.Side", "=", side)], title,
                       header=False, size=9.5, row=7, wrap=True, alt=title))
    return v, {"stage": ["stages", "honest", "seasons"], "season": ["seasons"]}


POPUP = "popup"


def page_popup():
    """Shown when pointing at a team in the standings on the first page."""
    v = [card(14, 24, 292, "Hovered title", 14, h=34), card(14, 53, 292, "Hovered subtitle", 9, MUTED, bold=False, h=24)]      # heights keep the cards from overlapping
    for i, (label, measure) in enumerate((("Projected wins (likely range)", "Hovered wins"), ("Top 6, no play-in needed", "Hovered top 6"),
                                          ("Goes through the play-in", "Hovered play-in"), ("If missing players were back", "Hovered if back"))):
        v += [text((11, 69 + 25 * i, 194, 24), [(label, 9, MUTED, False)]), card(206, 80 + 25 * i, 100, measure, 10, align="right", h=24)]
    return v + [card(14, 195, 292, "Hovered missing", 9, "#FFD2B8", bold=False, wrap=True, h=40)], {}


PAGES = [("playoffs", "Playoff picture", "bg_playoff_picture.jpg", page_playoff_picture), ("eda", "Season in context", "bg_eda.jpg", page_eda),
         ("team", "Team trend", "bg_team_trend.jpg", page_team), ("model", "Model", "bg_model.jpg", page_model)]


def build_report():
    shutil.rmtree(RP, ignore_errors=True)
    d, rs = RP / "definition", SCHEMA + "item/report/"
    write(RP / ".platform", platform("Report"))
    write(RP / "definition.pbir", {"$schema": rs + "definitionProperties/2.0.0/schema.json", "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write(d / "version.json", {"$schema": rs + "definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    at = {"visual": "1.8.95", "report": "2.0.95", "page": "1.3.95"}
    images = [{"name": p[2], "path": p[2], "type": "Image"} for p in PAGES]
    write(d / "report.json", {
        "$schema": rs + "definition/report/3.0.0/schema.json",
        "themeCollection": {"baseTheme": {"name": BASE, "reportVersionAtImport": at, "type": "SharedResources"},
                            "customTheme": {"name": THEME, "reportVersionAtImport": at, "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources", "items": [{"name": BASE, "path": f"BaseThemes/{BASE}.json", "type": "BaseTheme"}]},
                             {"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": THEME, "path": THEME, "type": "CustomTheme"}, *images]}],
        "objects": {"outspacePane": [{"properties": {"visible": lit(False), "expanded": lit(False)}}]},
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}})
    write(RP / f"StaticResources/SharedResources/BaseThemes/{BASE}.json", (ROOT / "assets" / f"{BASE}.json").read_text(encoding="utf-8-sig"))
    solid = lambda c: {"solid": {"color": c}}
    write(RP / "StaticResources/RegisteredResources" / THEME, {
        "name": THEME, "dataColors": [ORANGE, BLUE, GRAY, GREEN, RED, "#F2C14E", "#B48CF2", "#5AD1C8"], "background": PANEL, "foreground": INK, "tableAccent": ORANGE,
        "foregroundNeutralSecondary": MUTED, "foregroundNeutralTertiary": "#6E788C", "backgroundLight": LINE, "backgroundNeutral": "#3A4252",
        "textClasses": {"label": {"fontFace": SANS, "color": MUTED, "fontSize": 9}, "title": {"fontFace": SEMI, "color": INK, "fontSize": 10.5}, "callout": {"fontFace": SEMI, "color": INK, "fontSize": 27},
                        "header": {"fontFace": SEMI, "color": INK, "fontSize": 10}},
        "visualStyles": {"*": {"*": {"background": [{"show": False}], "border": [{"show": False}],
                                     "visualTooltip": [{"background": solid("#1B2230"), "titleFontColor": solid(MUTED), "valueFontColor": solid(INK)}]}}}})
    for p in PAGES:
        (RP / "StaticResources/RegisteredResources").mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "assets" / p[2], RP / "StaticResources/RegisteredResources" / p[2])
    ids = []
    for slug, title, picture, make in [*PAGES, (POPUP, "Team pop-up", None, page_popup)]:
        popup = slug == POPUP
        visuals, apart = make()
        pid = slug
        ids.append(pid)
        name = {v["key"]: v["key"].lower() for v in visuals if v["key"]}
        write(d / "pages" / pid / "page.json", {
            "$schema": rs + "definition/page/2.0.0/schema.json", "name": pid, "displayName": title, "displayOption": "ActualSize" if popup else "FitToPage",
            "height": 220 if popup else 900, "width": 320 if popup else 1600, **({"type": "Tooltip", "visibility": "HiddenInViewMode"} if popup else {}),
            "visualInteractions": [{"source": name[s], "target": name[t], "type": "NoFilter"} for s, ts in apart.items() for t in ts],
            "objects": {"background": [{"properties": {"color": fill(PANEL), "transparency": num(0)}}]} if popup else {"background": [{"properties": {"color": fill("#060910"), "transparency": num(0), "image": {"image": {
                "name": lit(picture), "url": {"expr": {"ResourcePackageItem": {"PackageName": "RegisteredResources", "PackageType": 1, "ItemName": picture}}}, "scaling": lit("Fit")}}}}],
                "outspace": [{"properties": {"color": fill("#060910"), "transparency": num(0)}}]}})
        cards = sorted((i for i, v in enumerate(visuals) if v["visual"]["visualType"] == "cardVisual"), key=lambda i: -visuals[i]["box"][3])
        for i, v in enumerate(visuals):
            z = cards.index(i) + 1 if i in cards else i * 1000 or 500      # cards lowest, largest first: they never cover a heading
            z = 90000 if v["visual"]["visualType"] == "pageNavigator" else z
            vid = name.get(v["key"]) or f"v{i:02}"
            x, y, w, h = v["box"]
            for f in v.get("filterConfig", {}).get("filters", []):
                f["name"] = hid(slug, vid, f["name"])
            write(d / "pages" / pid / "visuals" / vid / "visual.json", {
                "$schema": rs + "definition/visualContainer/2.1.0/schema.json", "name": vid, "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": i * 1000},
                "visual": v["visual"], **({"filterConfig": v["filterConfig"]} if "filterConfig" in v else {})})
    write(d / "pages/pages.json", {"$schema": rs + "definition/pagesMetadata/1.0.0/schema.json", "pageOrder": ids, "activePageName": ids[0]})


if __name__ == "__main__":
    build_model()
    build_report()
    write(ROOT / f"{NAME}.pbip", {"$schema": SCHEMA + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
    print(f"[dashboard] {len(TABLES)} tables, {len(MEASURES)} measures, {len(PAGES)} pages, reading {SOURCE}")
