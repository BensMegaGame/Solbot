"""Test 2: kopierbare MENSCHLICHE Trader finden (Axiom/Photon/Bloom), sortiert nach Rendite/Konstanz statt Dollar.
Quelle: SolanaTracker PnL-API. Nur Lesen, hoechstens 10 Abfragen.

Aufruf im Solbot-Ordner:
    cd data
    python3 test_wallets2.py
Ergebnis auf dem Bildschirm und in data/test_wallets2.json (kommt mit dem naechsten Bot-Lauf auf GitHub).
"""
import json, os, sys, time, statistics as st

HIER = os.path.dirname(os.path.abspath(__file__))
SOLBOT = os.path.dirname(HIER) if os.path.basename(HIER) == "data" else HIER
ENV = os.path.join(os.path.dirname(SOLBOT), ".env")
os.chdir(SOLBOT)
import requests

KEY = None
for z in open(ENV) if os.path.exists(ENV) else []:
    z = z.strip()
    if z.startswith("export "): z = z[7:]
    if z.startswith("SOLANATRACKER_KEY="): KEY = z.split("=", 1)[1].strip().strip('"').strip("'")
if not KEY: sys.exit("Kein SOLANATRACKER_KEY in " + ENV)

B = "https://data.solanatracker.io"
H = {"x-api-key": KEY, "User-Agent": "solbot-test/1.0"}
erg = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "abfragen": 0, "roh": {}}
MAX_ABFRAGEN = 10
MAX_TRADES_TAG = 30


def get(name, pfad, params=None):
    if erg["abfragen"] >= MAX_ABFRAGEN: print("  Limit erreicht:", name); return None
    time.sleep(1.2); erg["abfragen"] += 1
    try:
        r = requests.get(B + pfad, headers=H, params=params or {}, timeout=40)
        print(f"  HTTP {r.status_code}  {name}")
        j = r.json() if "json" in r.headers.get("content-type", "") else {"_text": r.text[:300]}
        erg["roh"][name] = j if len(json.dumps(j)) < 400_000 else {"_gekuerzt": str(j)[:20000]}
        return j if r.status_code == 200 else None
    except Exception as ex:
        print("  FEHLER", name, ex); erg["roh"][name] = {"_fehler": str(ex)[:300]}; return None


ruhig = {}   # wallet -> (trader, quelle)
abfragen = [  # (name, Parameter)
    ("menschen_30_roi", {"days": 30, "sort": "roi"}),
    ("menschen_30_tage", {"days": 30, "sort": "days"}),
    ("menschen_90_roi", {"days": 90, "sort": "roi"}),
    ("menschen_90_gewinnquote", {"days": 90, "sort": "win_percentage"}),
]
for name, p in abfragen:
    print(f"\n=== {name}")
    params = {"platform": "axiom,photon,bloom,axiom-flash", "direction": "desc", "limit": 100, "minTrades": 30,
              "minDays": 10 if p["days"] == 30 else 25, "minClosedTokens": 15, "minWinRate": 55,
              "maxSingleTokenPct": 25, "minInvested": 2000, "excludeArbitrage": "true", **p}
    d = get(name, "/v2/pnl/leaderboard/top", params)
    tr = (d or {}).get("traders") or []
    n_ruhig = 0
    for t in tr:
        P = t.get("period") or {}; c = t.get("counts") or {}
        tage = P.get("tradingDays") or 1; tpd = (c.get("trades") or 0) / tage
        idn = t.get("identity") or {}
        if any(idn.get(k) for k in ("bot", "pool", "developer", "hacker", "exchange")): continue
        if (P.get("roi") or 0) > 100000: continue                       # kaputte Werte
        if tpd <= MAX_TRADES_TAG:
            n_ruhig += 1; ruhig.setdefault(t["wallet"], (t, name))
    print(f"  {len(tr)} Wallets, davon <= {MAX_TRADES_TAG} Trades/Tag: {n_ruhig}")

liste = sorted(ruhig.values(), key=lambda x: -((x[0].get("period") or {}).get("days") or {}).get("profitable", 0))
print(f"\n=== Ruhige menschliche Trader gesamt: {len(liste)}")
for t, q in liste[:20]:
    P = t["period"]; c = t["counts"]
    print(f"  {t['wallet'][:8]} {c['trades'] / (P.get('tradingDays') or 1):5.1f} Tr/Tag | Coins {c.get('tokensTraded'):4} | "
          f"Ø Kauf {(t.get('averages') or {}).get('buy') or 0:>8,.0f}$ | realisiert {P.get('realized') or 0:>10,.0f}$ | ROI {P.get('roi') or 0:6.1f}% | "
          f"Tage +{P['days'].get('profitable')}/-{P['days'].get('losing')} | Gewinnquote {t.get('winRate')} | {q}")

# Positionen der 6 konstantesten: Haltedauer, Groesse der Coins
for t, q in liste[:6]:
    w = t["wallet"]
    print(f"\n=== Positionen {w[:8]}")
    d = get(f"positionen_{w[:8]}", f"/v2/pnl/wallets/{w}/positions", {"limit": 100})
    ps = (d or {}).get("positions") or []
    if not ps: continue
    hold = [p["timing"]["holdTimeSecs"] / 3600 for p in ps if (p.get("timing") or {}).get("holdTimeSecs")]
    gross = sum(1 for p in ps if ((p.get("meta") or {}).get("marketCap") or 0) >= 10e6)
    print(f"  {len(ps)} Positionen | Haltedauer Median {st.median(hold) if hold else 0:.1f} h | Coins >= 10 Mio $: {gross}/{len(ps)} | "
          f"Trades je Coin Median {st.median([p['counts']['total'] for p in ps]):.0f}")
    print("  Coins:", ", ".join(f"{(p.get('meta') or {}).get('symbol')}" for p in ps[:12]))

json.dump(erg, open("data/test_wallets2.json", "w"), indent=1, default=str)
print(f"\nFertig. {erg['abfragen']} Abfragen. Details in data/test_wallets2.json - kommt mit dem naechsten Bot-Lauf auf GitHub.")
