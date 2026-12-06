"""Test: gibt es Wallets, die GROSSE Solana-Coins handeln, lange halten und konstant verdienen?
Quelle: SolanaTracker PnL-API. Nur Lesen, hoechstens 16 Abfragen.

Aufruf im Solbot-Ordner:
    cd data
    python3 test_wallets.py
Ergebnis auf dem Bildschirm und in data/test_wallets.json (kommt mit dem naechsten Bot-Lauf auf GitHub).
"""
import json, os, sys, time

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
erg = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "abfragen": 0}
MAX_ABFRAGEN = 16


def get(name, pfad, params=None):
    if erg["abfragen"] >= MAX_ABFRAGEN: print("  Limit erreicht, uebersprungen:", name); return None
    time.sleep(1.2); erg["abfragen"] += 1
    try:
        r = requests.get(B + pfad, headers=H, params=params or {}, timeout=40)
        print(f"  HTTP {r.status_code}  {name}")
        j = r.json() if "json" in r.headers.get("content-type", "") else {"_text": r.text[:300]}
        erg.setdefault("roh", {})[name] = j if len(json.dumps(j)) < 400_000 else {"_gekuerzt": str(j)[:20000]}
        return j if r.status_code == 200 else None
    except Exception as ex:
        print("  FEHLER", name, ex); erg.setdefault("roh", {})[name] = {"_fehler": str(ex)[:300]}; return None


def feld(d, *pfade):
    for pf in pfade:
        x = d
        for k in pf.split("."):
            x = x.get(k) if isinstance(x, dict) else None
        if x is not None: return x
    return None


kandidaten = []   # (wallet, quelle)

# 1) Rangliste: 30 und 90 Tage, mit Filtern gegen Gluecksspieler und Bots
for tage in (30, 90):
    print(f"\n=== Rangliste {tage} Tage")
    d = get(f"rangliste_{tage}", "/v2/pnl/leaderboard/top",
            {"days": tage, "sort": "realized", "direction": "desc", "limit": 100, "minTrades": 20,
             "minDays": 10 if tage == 30 else 25, "maxSingleTokenPct": 30, "excludeArbitrage": "true"})
    tr = (d or {}).get("traders") or []
    print(f"  {len(tr)} Wallets")
    for t in tr[:15]:
        idn = t.get("identity") or {}
        print(f"   {t.get('wallet', '')[:8]}  realisiert {feld(t, 'period.realized', 'ending.pnl.realized') or 0:>12,.0f} $"
              f" | Trades {feld(t, 'counts.trades')} | Coins {feld(t, 'counts.tokensTraded')} | Gewinnquote {t.get('winRate')}"
              f" | Tage {feld(t, 'period.tradingDays')} | Markierung {idn.get('type') or ''} {'BOT' if idn.get('bot') else ''}")
    for t in tr:
        idn = t.get("identity") or {}
        if any(idn.get(k) for k in ("bot", "pool", "developer", "hacker", "exchange")): continue
        kandidaten.append((t.get("wallet"), f"rangliste_{tage}"))

# 2) Top-Haendler von 3 grossen Coins aus Bot E's Liste
uni = (json.load(open("data/bot_e_meta.json")).get("universe") or [])[:3] if os.path.exists("data/bot_e_meta.json") else []
for mint in uni:
    print(f"\n=== Top-Haendler von {mint[:8]}")
    d = get(f"haendler_{mint[:8]}", f"/v2/pnl/tokens/{mint}/traders", {"sort": "realized", "direction": "desc", "limit": 50})
    tr = (d or {}).get("traders") or (d or {}).get("data") or (d if isinstance(d, list) else [])
    print(f"  {len(tr)} Wallets, Felder: {list(tr[0].keys())[:20] if tr else '-'}")
    for t in tr[:5]:
        w = t.get("wallet") or t.get("owner")
        print(f"   {str(w)[:8]}  {json.dumps({k: t.get(k) for k in list(t.keys())[:8]}, default=str)[:200]}")
    for t in tr[:10]:
        w = t.get("wallet") or t.get("owner")
        if w: kandidaten.append((w, f"haendler_{mint[:8]}"))

# 3) Positionen von bis zu 9 Wallets: Haltedauer, gehandelte Coins
gesehen = set(); auswahl = []
for w, q in kandidaten:
    if w and w not in gesehen: gesehen.add(w); auswahl.append((w, q))
reihe = [x for x in auswahl if x[1].startswith("rangliste")][:5] + [x for x in auswahl if x[1].startswith("haendler")][:4]
erg["auswahl"] = reihe
for w, q in reihe:
    print(f"\n=== Wallet {w[:8]} ({q})")
    d = get(f"positionen_{w[:8]}", f"/v2/pnl/wallets/{w}/positions", {"limit": 100})
    pos = (d or {}).get("positions") or (d or {}).get("data") or (d if isinstance(d, list) else [])
    print(f"  {len(pos)} Positionen, Felder: {list(pos[0].keys())[:25] if pos else '-'}")
    for p in pos[:3]: print("   ", json.dumps(p, default=str)[:300])

json.dump(erg, open("data/test_wallets.json", "w"), indent=1, default=str)
print(f"\nFertig. {erg['abfragen']} Abfragen. Details in data/test_wallets.json - kommt mit dem naechsten Bot-Lauf auf GitHub.")
