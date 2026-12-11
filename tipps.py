"""Bundesliga-Tipps nach erwarteten Punkten (Kicktipp 4/3/2, Remis ohne Differenzbonus).

Grundlage: Buchmacherquoten (football.get_match_odds), umgerechnet in ein Poisson-Ergebnisraster.
Fehlen die Quoten, rechnet das eigene Torraten-Modell (Vorsaison halb gewichtet + laufende Saison).
"""
import datetime
import sys
from math import exp, factorial

from sports_skills import football

P = lambda x, l: exp(-l) * l**x / factorial(x)
def grid(lh, la): return {(i, j): P(i, lh) * P(j, la) for i in range(11) for j in range(11)}
def hda(g):
    h = sum(p for (i, j), p in g.items() if i > j); d = sum(p for (i, j), p in g.items() if i == j)
    return h, d, 1 - h - d
def fit(mh, ma, mo):
    def err(a, b):
        g = grid(a, b); h, _, aw = hda(g); o = sum(p for (i, j), p in g.items() if i + j > 2)
        return (h - mh) ** 2 + (aw - ma) ** 2 + (o - mo) ** 2
    b = min((err(a / 100, c / 100), a, c) for a in range(20, 420, 4) for c in range(20, 420, 4))
    b = min((err(x / 100, y / 100), x, y) for x in range(b[1] - 4, b[1] + 5) for y in range(b[2] - 4, b[2] + 5))
    return b[1] / 100, b[2] / 100
sgn = lambda i, j: (i > j) - (i < j)
def pts(t, o):
    if t == o: return 4
    if sgn(*t) != sgn(*o): return 0
    return 3 if t[0] != t[1] and t[0] - t[1] == o[0] - o[1] else 2

LAST = {"Bayern Munich": (122, 36), "Borussia Dortmund": (70, 34), "RB Leipzig": (66, 47), "VfB Stuttgart": (71, 49),
        "TSG Hoffenheim": (65, 52), "Bayer Leverkusen": (68, 47), "SC Freiburg": (51, 57), "Eintracht Frankfurt": (61, 65),
        "FC Augsburg": (45, 61), "Mainz": (44, 53), "1. FC Union Berlin": (44, 58), "Borussia Mönchengladbach": (42, 53),
        "Hamburg SV": (40, 54), "FC Cologne": (49, 63), "Werder Bremen": (37, 60)}
PROM = {"Schalke 04": (0.85, 1.15), "SC Paderborn 07": (0.78, 1.32), "SV Elversberg": (0.74, 1.38)}
NOW, PL = {}, {}
for st in football.get_season_standings(season_id="bundesliga-2026")["data"]["standings"]:
    if st.get("type") != "TOTAL": continue
    for e in st["entries"]:
        n = e["team"]["name"]; NOW[n] = (e["goals_for"], e["goals_against"]); PL[n] = e["played"]
LG = sum(g / 34 for g, _ in LAST.values()) / len(LAST)
def rates(n):
    nf, na = NOW[n]; p = PL[n]
    if n in LAST: gf, ga = LAST[n]; return (gf / 2 + nf) / (17 + p), (ga / 2 + na) / (17 + p)
    aa, dd = PROM[n]; return (aa * LG * 10 + nf) / (10 + p), (dd * LG * 10 + na) / (10 + p)
def model_grid(h, a):
    g = {}
    for k in (1.0, 0.75):
        hf, hg = rates(h); af, ag = rates(a)
        lh = (1 + k * (hf / LG - 1)) * (1 + k * (ag / LG - 1)) * 1.85 * 1.10
        la = (1 + k * (af / LG - 1)) * (1 + k * (hg / LG - 1)) * 1.85 * 0.90
        for s, p in grid(lh, la).items(): g[s] = g.get(s, 0) + 0.5 * p
    return g

start = datetime.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else datetime.date.today()
odds = football.get_match_odds(competition_id="bundesliga")["data"]
by_ko = {}
for f in odds.get("fixtures", []): by_ko.setdefault(f.get("kickoff_utc", "")[:13], []).append(f)
games = []
for d in range(0, 4):
    day = (start + datetime.timedelta(days=d)).isoformat()
    for e in football.get_daily_schedule(date=day).get("data", {}).get("events", []):
        if e.get("competition", {}).get("id") != "bundesliga" or e["status"] != "not_started": continue
        c = {x["qualifier"]: x["team"]["name"] for x in e["competitors"]}
        games.append((e["start_time"], c["home"], c["away"]))
print(f"Quoten: {len(odds.get('fixtures', []))} Spiele | {odds.get('message', '')}")
for ko, h, a in games:
    g, src = model_grid(h, a), "Modell"
    mh, md, ma = hda(g)
    for f in by_ko.get(ko[:13], []):
        fh = f["home_team"]["name"].lower()
        if any(w[:4].lower() in fh for w in h.replace(".", "").split() if len(w) > 3):
            ip, it = f["implied_probabilities"], f["implied_total_goals_2_5"]
            g, src = grid(*fit(ip["home"], ip["away"], it["over"])), "Markt"
    ev = sorted(((sum(p * pts(t, o) for o, p in g.items()), t) for t in [(i, j) for i in range(7) for j in range(7)]), reverse=True)
    ph, pd, pa = hda(g); goals = sum((i + j) * p for (i, j), p in g.items())
    line = (f"{ko} {h[:14]:14s}-{a[:16]:16s} [{src}] H{ph*100:3.0f}/U{pd*100:3.0f}/A{pa*100:3.0f}"
            + (f" (Modell {mh*100:.0f}/{md*100:.0f}/{ma*100:.0f})" if src == "Markt" else "")
            + f" Tore {goals:.1f} | " + "  ".join(f"{t[0]}:{t[1]}={e:.2f}" for e, t in ev[:6]))
    if "Frankfurt" in h + a:
        home = "Frankfurt" in h; b = next((e, t) for e, t in ev if (t[0] > t[1] if home else t[1] > t[0]))
        line += f" | bester Frankfurt-Sieg {b[1][0]}:{b[1][1]}={b[0]:.2f}"
    print(line)
