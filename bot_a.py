"""Bot A v4 – "Use-Case-Wende" (Paper). Ersetzt "Micro-Cap-Lotterie" (v3, 237 $ -> 59 $), ab 06.12.2026.

IDEE (Wette des Nutzers, NICHT durch einen Backtest belegt):
  BTC ist bis 40.800 $ gefallen (Dez. 2026). Der Nutzer erwartet eine Aufwaertsphase. Bot A kauft dann die
  Solana-Tokens mit echtem Nutzen (keine Memes), die schon wieder STARK laufen UND rechnerisch noch viel Luft
  bis zu ihrem Kurs von vor 30 Tagen haben.
  Backtest 06.12. (153 Use-Case-Tokens, Tageskurse 12/2025-12/2026): nur 2-5 Wende-Signale im ganzen Jahr,
  "Staerkste kaufen" meist -9 bis -22 % je Signal, mittlerer Token 0,33x ueber das Jahr. Das Jahr hatte aber
  keine echte Aufwaertsphase - fuer genau diese ist der Bot gedacht. Darum: Paper-Experiment, Ergebnis offen.

UNIVERSUM (automatisch, CoinGecko, stuendlich):
  Kategorie "solana-ecosystem" MINUS alles, was CoinGecko zusaetzlich als Meme, Stablecoin, Staking-/Wrapped-
  Token, tokenisierte Aktie/RWA fuehrt, MINUS Namen wie ETF/Treasury/Fund/Staked/Fan Token (die Kategorie-
  Einteilung allein liess im Backtest 93 solche Eintraege durch). Nur Tokens mit Solana-Adresse.
  Mindestens: Marketcap 10 Mio $, Volumen 24h 300k $ und >= 3 % der Marketcap, Solana-Liquiditaet >= 100k $.

AUSWAHL ("starke Coins mit gutem Deal"):
  1. stark:  7-Tage-Kurs mind. 5 Prozentpunkte besser als SOL und selbst im Plus; 24 h nicht unter -5 %;
             letzte Stunde nicht unter -3 % (kein Kauf in einen laufenden Abverkauf).
  2. Deal:   Chance/Risiko. Ziel = Kurs von vor 30 Tagen, Risiko = Stop 15 %.
             Chance = Ziel/Kurs - 1. Verlangt: Chance >= 30 % (= Chance/Risiko >= 2, und das erste
             Gewinnziel +30 % liegt noch unter dem alten Kursniveau).
  3. Rangfolge: Punkte = Chance/Risiko (max. 4) x (1 + Vorsprung vor SOL in 7 Tagen).
  Gekauft wird der Bestplatzierte, solange ein Platz frei ist.

KAUF: 32 % des aktuellen Kapitals je Position, max. 3 offen, Start 500 $. Jupiter-Quote wie alle Paper-Bots.
  Derselbe Coin nach Verkauf 7 Tage gesperrt.
VERKAUF ("Swing"):
  - Stop -15 % (solange noch nichts verkauft wurde)
  - bei +30 %: Haelfte verkaufen; Rest mit Trailing -15 % vom Hoechststand
  - spaetestens nach 30 Tagen alles raus
Kein automatischer Abbruch (Paper, Wunsch des Nutzers).
"""
import os, re, time
import requests
from common import *

BOT = "Bot A"
VERSION = "a4"
POS_FRAC, MAX_POS = 0.32, 3
STOP = -0.15
TP, TP_FRAC = 0.30, 0.50
TRAIL = -0.15
MAX_HOLD_D = 30
SPERRE_H = 7 * 24

MIN_MCAP, MIN_VOL, MIN_VOL_MCAP, MIN_LIQ = 10_000_000, 300_000, 0.03, 100_000
REL7_MIN = 5.0          # Prozentpunkte besser als SOL in 7 Tagen
CH24_MIN, CH1_MIN = -5.0, -3.0
CHANCE_MIN = 0.30       # Chance bis Kurs von vor 30 Tagen
RR_MAX = 4.0

CG = "https://api.coingecko.com/api/v3"
CG_ALLE_S = 3600        # Marktdaten stuendlich
CG_KAT_S = 24 * 3600    # Ausschluss-Kategorien und Solana-Adressen taeglich
AUSSCHLUSS = ["meme-token", "solana-meme-coins", "pump-fun", "dog-themed-coins", "cat-themed-coins", "frog-themed-coins",
              "ai-meme-coins", "political-meme", "celebrity-themed-coins", "stablecoins", "usd-stablecoin",
              "liquid-staking-tokens", "liquid-staking", "wrapped-tokens", "bridged-tokens", "tokenized-stock",
              "tokenized-gold", "xstocks-ecosystem", "real-world-assets-rwa", "fan-token"]
MANUELL_RAUS = {"stonk-3", "capybobo", "antfun"}   # Memes, die CoinGecko nicht als Meme fuehrt (Backtest 06.12.)
NAME_RAUS = re.compile(r"etf|ishares|ondo|treasury|fund|staked|restaked|pre-ipo|prestocks|fan token|usd|yield|"
                       r"credit|bond|btc|bitcoin|trust|s&p|securitize|janus|blackrock|vaneck|circle|reinsurance|"
                       r"leveraged|gold|silver|oil|liquidstone|strategy token|portfolio|stable|liquidity provider", re.I)


def cg(pfad, params=None):
    """CoinGecko gratis (ohne Schluessel, wenige Abfragen/Minute) - bei 429 einmal warten."""
    for v in range(2):
        try:
            r = requests.get(CG + pfad, params=params or {}, headers=UA, timeout=40)
            if r.status_code == 429: time.sleep(20); continue
            if r.status_code != 200: print(f"  CoinGecko HTTP {r.status_code} {pfad}"); return None
            time.sleep(2.5); return r.json()
        except Exception as ex:
            print("  CoinGecko Fehler:", ex); time.sleep(3)
    return None


def versionswechsel():
    alt = load("bot_a_state.json", None)
    if not alt or alt.get("version") == VERSION: return
    os.makedirs(os.path.join(DATA, "archive"), exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M", time.gmtime())
    for name in ("bot_a_state.json", "bot_a_cooldown.json", "bot_a_seen.json"):
        p = os.path.join(DATA, name)
        if os.path.exists(p): os.replace(p, os.path.join(DATA, "archive", f"{name[:-5]}_{alt.get('version', 'a3')}_{stamp}.json"))
    print(f"{BOT}: Strategiewechsel auf {VERSION} - alter Stand archiviert, Neustart mit {START_CAPITAL:.0f} $")


def stammdaten(meta, now):
    """Taeglich: Solana-Adressen aller CoinGecko-Coins + Ausschluss-Kategorien (verteilt auf mehrere Laeufe)."""
    if now - meta.get("t_adressen", 0) >= CG_KAT_S:
        d = cg("/coins/list", {"include_platform": "true"})
        if d:
            meta["adressen"] = {x["id"]: x["platforms"]["solana"] for x in d
                                if (x.get("platforms") or {}).get("solana")}
            meta["t_adressen"] = now
        return   # eine grosse Abfrage pro Lauf reicht
    kat = meta.setdefault("kategorien", {})
    for c in AUSSCHLUSS[:]:
        if now - kat.get(c, {}).get("t", 0) < CG_KAT_S: continue
        ids = []
        for seite in (1, 2, 3, 4):
            d = cg("/coins/markets", {"vs_currency": "usd", "category": c, "per_page": 250, "page": seite})
            if not d: break
            ids += [x["id"] for x in d]
            if len(d) < 250: break
        kat[c] = {"t": now, "ids": ids}
        return   # eine Kategorie pro Lauf (Gratis-Limit)


def marktdaten(meta, now):
    if now - meta.get("t_markt", 0) < CG_ALLE_S and meta.get("markt"): return
    rows = []
    for seite in (1, 2):
        d = cg("/coins/markets", {"vs_currency": "usd", "category": "solana-ecosystem", "order": "market_cap_desc",
                                  "per_page": 250, "page": seite, "price_change_percentage": "24h,7d,30d"})
        if not d: break
        rows += d
        if len(d) < 250: break
    felder = ("id", "symbol", "name", "current_price", "market_cap", "total_volume", "price_change_percentage_24h_in_currency",
              "price_change_percentage_7d_in_currency", "price_change_percentage_30d_in_currency")
    if rows: meta["markt"], meta["t_markt"] = [{k: x.get(k) for k in felder} for x in rows], now


def kandidaten(meta):
    """Liste aller Use-Case-Coins mit Bewertung, bester zuerst. Liefert (liste, sol_7d)."""
    rows = meta.get("markt") or []
    sol = next((x for x in rows if x.get("id") == "solana"), None)
    sol7 = (sol or {}).get("price_change_percentage_7d_in_currency")
    if sol7 is None: return [], None
    raus = set()
    for v in (meta.get("kategorien") or {}).values(): raus |= set(v.get("ids") or [])
    adr = meta.get("adressen") or {}
    out = []
    for x in rows:
        cid = x.get("id")
        if cid == "solana" or cid in raus or cid in MANUELL_RAUS or cid not in adr: continue
        if NAME_RAUS.search(f"{x.get('name', '')} {x.get('symbol', '')}"): continue
        mc, vol, px = x.get("market_cap") or 0, x.get("total_volume") or 0, x.get("current_price") or 0
        c24 = x.get("price_change_percentage_24h_in_currency"); c7 = x.get("price_change_percentage_7d_in_currency")
        c30 = x.get("price_change_percentage_30d_in_currency")
        if None in (c24, c7, c30) or px <= 0: continue
        if abs(c30) < 5 and abs(c7) < 2: continue                     # stablecoin-artig, bewegt sich nicht
        e = {"id": cid, "sym": (x.get("symbol") or "").upper(), "addr": adr[cid], "mcap": mc, "vol": vol,
             "c24": round(c24, 1), "c7": round(c7, 1), "c30": round(c30, 1), "rel7": round(c7 - sol7, 1)}
        chance = 1 / (1 + c30 / 100) - 1 if c30 > -100 else 0
        e["chance"] = round(chance, 3); e["rr"] = round(chance / -STOP, 2)
        gruende = []
        if mc < MIN_MCAP: gruende.append("mcap")
        if vol < MIN_VOL or vol < MIN_VOL_MCAP * mc: gruende.append("volumen")
        if c7 <= 0 or e["rel7"] < REL7_MIN: gruende.append("nicht stark")
        if c24 < CH24_MIN: gruende.append("24h schwach")
        if chance < CHANCE_MIN: gruende.append("wenig luft")
        e["punkte"] = round(min(e["rr"], RR_MAX) * (1 + e["rel7"] / 100), 2) if not gruende else 0
        e["ok"] = not gruende; e["gruende"] = gruende
        out.append(e)
    out.sort(key=lambda e: (not e["ok"], -e["punkte"], -e["rel7"]))
    return out, sol7


def dex_paare(addrs):
    """{mint: groesster Solana-Pool} (DexScreener, 30 je Abfrage)."""
    out = {}; addrs = list(dict.fromkeys(addrs))
    for k in range(0, len(addrs), 30):
        for p in get(f"{DS}/tokens/v1/solana/{','.join(addrs[k:k + 30])}") or []:
            a = (p.get("baseToken") or {}).get("address")
            if p.get("chainId") != "solana" or not a: continue
            if a not in out or ((p.get("liquidity") or {}).get("usd") or 0) > ((out[a].get("liquidity") or {}).get("usd") or 0):
                out[a] = p
        time.sleep(0.4)
    return out


def fl(p, *ks):
    for k in ks: p = (p or {}).get(k)
    try: return float(p) if p is not None else None
    except (TypeError, ValueError): return None


def main():
    versionswechsel()
    pf = Paper("bot_a", rebuy_sperre_h=SPERRE_H); st = pf.s; st["version"] = VERSION; st["strategy"] = "usecase_wende"
    now = time.time(); log = []
    meta = load("bot_a_meta.json", {})
    cache = load("bot_a_cache.json", {})
    vorher = (cache.get("t_adressen"), cache.get("t_markt"), len(cache.get("kategorien") or {}),
              sum(v.get("t", 0) for v in (cache.get("kategorien") or {}).values()))
    stammdaten(cache, now)
    marktdaten(cache, now)
    if vorher != (cache.get("t_adressen"), cache.get("t_markt"), len(cache.get("kategorien") or {}),
                  sum(v.get("t", 0) for v in (cache.get("kategorien") or {}).values())):
        save("bot_a_cache.json", cache)
    # erst kaufen, wenn alle Ausschluss-Kategorien und die Solana-Adressen geladen sind (sonst rutschen Memes durch)
    bereit = bool(cache.get("adressen")) and all(c in (cache.get("kategorien") or {}) for c in AUSSCHLUSS)
    liste, sol7 = kandidaten(cache)
    gute = [e for e in liste if e["ok"]] if bereit else []

    paare = dex_paare(list(st["positions"]) + [e["addr"] for e in gute[:10]])
    prices = {}

    # 1) Positionen verwalten
    for a, pos in list(st["positions"].items()):
        p = paare.get(a); px = fl(p, "priceUsd") or 0; liq = fl(p, "liquidity", "usd") or 0
        if px <= 0: continue
        prices[a] = px
        pos["peak"] = max(pos.get("peak", px), px)
        x = px / pos["entry"] - 1
        warum, frac = None, 0
        if held_seconds(pos) >= MAX_HOLD_D * 86400: warum, frac = "30 tage", 1.0
        elif not pos.get("tp"):
            if x <= STOP: warum, frac = "stop", 1.0
            elif x >= TP: warum, frac = "tp30", TP_FRAC
        elif px / pos["peak"] - 1 <= TRAIL: warum, frac = "trailing", 1.0
        if warum and pf.sell(a, px, frac, liq, warum):
            log.append((pos["sym"], f"verkauft {frac:.0%} ({warum}) bei {x:+.0%}"))
            if warum == "tp30" and a in st["positions"]: st["positions"][a]["tp"] = True

    # 2) Kaufen: Bestplatzierte, solange Platz frei
    kapital = pf.mark(dict(prices)); st["equity"].pop()          # nur Wert berechnen, Equity-Punkt kommt am Ende
    gekauft = 0
    for e in gute:
        if len(st["positions"]) >= MAX_POS: break
        a = e["addr"]
        if a in st["positions"] or pf.gesperrt(a): continue
        p = paare.get(a); px = fl(p, "priceUsd") or 0; liq = fl(p, "liquidity", "usd") or 0; c1 = fl(p, "priceChange", "h1")
        info = dict(e, t=now_iso(), px=px, liq=liq, h1=c1, sol7=round(sol7, 1))
        if px <= 0: info["ergebnis"] = "kein Solana-Kurs"
        elif liq < MIN_LIQ: info["ergebnis"] = f"Solana-Liquiditaet {liq:,.0f} $ zu klein"
        elif c1 is not None and c1 < CH1_MIN: info["ergebnis"] = f"letzte Stunde {c1:+.1f} % - warten"
        else:
            usd = round(min(kapital * POS_FRAC, st["cash"] - 1), 2)
            if usd < 20: info["ergebnis"] = "kein Cash"
            elif pf.buy(e["sym"], a, px, usd, liq, f"rel7 {e['rel7']:+.0f}pp, chance {e['chance']:.0%}, punkte {e['punkte']}"):
                prices[a] = px; gekauft += 1; info["ergebnis"] = "gekauft"
                log.append((e["sym"], f"GEKAUFT {usd:.0f} $ | 7d {e['c7']:+.0f}% (SOL {sol7:+.0f}%), 30d {e['c30']:+.0f}%, Chance {e['chance']:.0%}"))
            else: info["ergebnis"] = "kein Kauf (Jupiter: Route/Impact/Abweichung)"
        letzte = meta.setdefault("gemeldet", {})
        if info["ergebnis"] == "gekauft" or now - letzte.get(a, 0) > 6 * 3600:   # Signal-Log ohne Wiederholung alle 5 Min
            letzte[a] = now; append_jsonl("bot_a_signals.jsonl", info)
    meta["gemeldet"] = {k: v for k, v in (meta.get("gemeldet") or {}).items() if now - v < 86400}

    save("bot_a_kandidaten.json", {"t": now_iso(), "bereit": bereit, "sol_7d": sol7, "markt_von": cache.get("t_markt"),
                                   "anzahl_usecase": len(liste), "anzahl_ok": len(gute), "top": liste[:25]})
    st["coverage"] = {"t": now_iso(), "usecase": len(liste), "kandidaten_ok": len(gute), "gekauft": gekauft,
                      "sol_7d": sol7, "bereit": bereit, "ausschluss_kategorien": f"{len(cache.get('kategorien') or {})}/{len(AUSSCHLUSS)}",
                      "adressen": len(cache.get("adressen") or {})}
    save("bot_a_meta.json", meta)
    val = pf.mark(prices); pf.commit()
    print(f"{BOT} [use-case-wende]: equity {val:.2f} | cash {st['cash']:.2f} | positionen {len(st['positions'])} "
          f"| use-case {len(liste)} | kandidaten {len(gute)} | SOL 7d {sol7}"
          + ("" if bereit else f" | LAEDT NOCH Listen ({len(cache.get('kategorien') or {})}/{len(AUSSCHLUSS)} Kategorien) - kauft noch nicht"))
    for sym, txt in log[:10]: print(f"   {str(sym):<10} {txt}")


if __name__ == "__main__":
    main()
