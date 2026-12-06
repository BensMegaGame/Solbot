"""Daten fuer den Backtest "neuer Bot A": Solana Use-Case-Tokens (keine Memes), Tageskurse der letzten 365 Tage.
Quelle: CoinGecko (gratis, ohne Schluessel). Nur Lesen. Dauer ca. 20-30 Minuten (CoinGecko erlaubt nur wenige Abfragen/Minute).

Aufruf im Solbot-Ordner:
    cd data
    python3 hole_usecase.py
Kann abgebrochen und neu gestartet werden - bereits geholte Coins werden uebersprungen.
Ergebnis in data/bt_usecase/ (kommt mit dem naechsten Bot-Lauf auf GitHub).
"""
import json, os, sys, time

HIER = os.path.dirname(os.path.abspath(__file__))
SOLBOT = os.path.dirname(HIER) if os.path.basename(HIER) == "data" else HIER
os.chdir(SOLBOT)
import requests

OUT = "data/bt_usecase"
os.makedirs(OUT, exist_ok=True)
B = "https://api.coingecko.com/api/v3"
H = {"User-Agent": "solbot-backtest/1.0", "accept": "application/json"}
MIN_MCAP = 2_000_000          # heute mind. 2 Mio $ - bewusst tief, damit auch stark gefallene Projekte drin sind
# Kategorien, die NICHT Use-Case sind (werden ausgeschlossen, wenn ein Coin auch darin steht)
AUSSCHLUSS = ["meme-token", "solana-meme-coins", "pump-fun", "dog-themed-coins", "cat-themed-coins", "frog-themed-coins",
              "ai-meme-coins", "political-meme", "celebrity-themed-coins", "stablecoins", "usd-stablecoin",
              "liquid-staking-tokens", "liquid-staking", "wrapped-tokens", "bridged-tokens", "tokenized-stock",
              "tokenized-gold", "xstocks-ecosystem", "rwa-tokenized-stocks"]
n_abfragen = 0


def get(pfad, params=None, versuche=6):
    global n_abfragen
    for v in range(versuche):
        time.sleep(7)        # ~8 Abfragen pro Minute - unter dem Gratis-Limit
        try:
            r = requests.get(B + pfad, params=params or {}, headers=H, timeout=40)
            n_abfragen += 1
            if r.status_code == 429:
                print("   CoinGecko: zu viele Abfragen, warte 60 s ..."); time.sleep(60); continue
            if r.status_code != 200:
                print(f"   HTTP {r.status_code} {pfad}: {r.text[:150]}"); return None
            return r.json()
        except Exception as ex:
            print("   Fehler:", ex); time.sleep(10)
    return None


def kategorie(cat):
    """alle Coins einer Kategorie (Markt-Daten), seitenweise"""
    out = []
    for seite in range(1, 9):
        d = get("/coins/markets", {"vs_currency": "usd", "category": cat, "order": "market_cap_desc",
                                   "per_page": 250, "page": seite})
        if not d: break
        out += d
        if len(d) < 250: break
    return out


# 1) Liste: Solana-Oekosystem minus Ausschluss-Kategorien
liste_pfad = f"{OUT}/liste.json"
if os.path.exists(liste_pfad):
    liste = json.load(open(liste_pfad)); print(f"Liste vorhanden: {len(liste['coins'])} Coins")
else:
    print("Lade Solana-Oekosystem von CoinGecko ...")
    sol = kategorie("solana-ecosystem")
    print(f"  {len(sol)} Coins im Solana-Oekosystem")
    raus = {}
    for cat in AUSSCHLUSS:
        ids = [x["id"] for x in kategorie(cat)]
        print(f"  Ausschluss {cat}: {len(ids)} Coins")
        for i in ids: raus.setdefault(i, []).append(cat)
    coins, ausgeschlossen = [], []
    for x in sol:
        if (x.get("market_cap") or 0) < MIN_MCAP: continue
        e = {k: x.get(k) for k in ("id", "symbol", "name", "market_cap", "total_volume", "current_price", "ath", "ath_date")}
        if x["id"] in raus: e["grund"] = raus[x["id"]]; ausgeschlossen.append(e)
        else: coins.append(e)
    liste = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "min_mcap": MIN_MCAP, "ausschluss": AUSSCHLUSS,
             "coins": coins, "ausgeschlossen": ausgeschlossen}
    json.dump(liste, open(liste_pfad, "w"), indent=1)
    print(f"Use-Case-Coins (ab {MIN_MCAP / 1e6:.0f} Mio $): {len(coins)} | als Meme/Stable/usw. ausgeschlossen: {len(ausgeschlossen)}")

# 2) Tageskurse 365 Tage (Kurs, Marketcap, Volumen) - plus SOL und BTC als Vergleich
ids = ["solana", "bitcoin"] + [c["id"] for c in liste["coins"]]
for i, cid in enumerate(ids, 1):
    pfad = f"{OUT}/k_{cid}.json"
    if os.path.exists(pfad): continue
    d = get(f"/coins/{cid}/market_chart", {"vs_currency": "usd", "days": 365, "interval": "daily"})
    if d is None: print(f"[{i}/{len(ids)}] {cid}: keine Daten"); continue
    json.dump({"id": cid, "p": d.get("prices"), "m": d.get("market_caps"), "v": d.get("total_volumes")}, open(pfad, "w"))
    print(f"[{i}/{len(ids)}] {cid}: {len(d.get('prices') or [])} Tage")

json.dump({"fertig": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "abfragen": n_abfragen}, open(f"{OUT}/stand.json", "w"))
print(f"\nFERTIG. {n_abfragen} Abfragen. Daten in {OUT}/ - kommen mit dem naechsten Bot-Lauf auf GitHub.")
