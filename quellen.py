"""
Die drei Preisquellen des Flug-Wächters.

Jede Quelle liefert eine Liste von "Angeboten" (dicts) mit denselben Feldern:
    quelle, von, nach, hin, rueck, preis, airline, direkt, link, gecacht
  - hin / rueck:  "YYYY-MM-DD" oder "YYYY-MM-DDTHH:MM"
  - preis:        Euro pro Person für Hin + Rück
  - gecacht:      True, wenn der Preis aus einem Zwischenspeicher kommt (Aviasales)
"""

import time
from datetime import date, timedelta

import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (Flug-Waechter; privat)"}
WOCHENTAGE = {"Mo": 0, "Di": 1, "Mi": 2, "Do": 3, "Fr": 4, "Sa": 5, "So": 6}
RYANAIR_TAGE = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]


# ----------------------------------------------------------------------------
# Hilfsfunktionen
# ----------------------------------------------------------------------------

def wochenenden(cfg, heute=None):
    """Liefert (donnerstag, montag) für jedes Wochenende im Suchzeitraum, das noch kommt."""
    heute = heute or date.today()
    start = max(date.fromisoformat(cfg["von_datum"]), heute + timedelta(days=1))
    ende = date.fromisoformat(cfg["bis_datum"])
    sonntag = start + timedelta(days=(6 - start.weekday()) % 7)  # erster Sonntag ab Start
    while sonntag - timedelta(days=3) <= ende:
        do, mo = sonntag - timedelta(days=3), sonntag + timedelta(days=1)
        yield max(do, start), mo
        sonntag += timedelta(days=7)


def erlaubt(cfg, hin: date, rueck: date) -> bool:
    """Prüft die Wochenend-Regel aus der config."""
    hin_ok = hin.weekday() in [WOCHENTAGE[t] for t in cfg["hinflug_tage"]]
    rueck_ok = rueck.weekday() in [WOCHENTAGE[t] for t in cfg["rueckflug_tage"]]
    naechte = (rueck - hin).days
    return hin_ok and rueck_ok and cfg["min_naechte"] <= naechte <= cfg["max_naechte"]


def _get(url, params, versuche=3):
    """GET mit ein paar Wiederholungen, falls der Server kurz zickt."""
    fehler = RuntimeError("Anfrage fehlgeschlagen")
    for i in range(versuche):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=30)
            if r.status_code == 429:  # zu viele Anfragen -> kurz warten
                fehler = RuntimeError("HTTP 429 (zu viele Anfragen)")
                time.sleep(10 * (i + 1))
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            fehler = e
            if i < versuche - 1:
                time.sleep(3 * (i + 1))
    raise fehler


# ----------------------------------------------------------------------------
# 1) Ryanair – kostenlos, ohne Account, sehr genau
# ----------------------------------------------------------------------------

def ryanair(cfg):
    url = "https://www.ryanair.com/api/farfnd/v4/roundTripFares"
    ziele = set(cfg["ziele"])
    angebote = []
    for von in cfg["abflughaefen"]:
        for do, mo in wochenenden(cfg):
            params = {
                "departureAirportIataCode": von,
                "arrivalCountryCode": "es",
                "outboundDepartureDateFrom": do.isoformat(),
                "outboundDepartureDateTo": (mo - timedelta(days=2)).isoformat(),  # bis Samstag
                "inboundDepartureDateFrom": (mo - timedelta(days=1)).isoformat(),  # ab Sonntag
                "inboundDepartureDateTo": mo.isoformat(),
                "outboundDepartureDaysOfWeek": ",".join(RYANAIR_TAGE[WOCHENTAGE[t]] for t in cfg["hinflug_tage"]),
                "inboundDepartureDaysOfWeek": ",".join(RYANAIR_TAGE[WOCHENTAGE[t]] for t in cfg["rueckflug_tage"]),
                "durationFrom": cfg["min_naechte"],
                "durationTo": cfg["max_naechte"],
                "priceValueTo": cfg["max_preis"],
                "market": "de-de",
                "currency": "EUR",
            }
            try:
                daten = _get(url, params)
            except Exception as e:
                print(f"  Ryanair {von} {do}: Fehler {e}")
                continue
            for f in daten.get("fares", []):
                nach = f["outbound"]["arrivalAirport"]["iataCode"]
                hin = f["outbound"]["departureDate"][:16]
                rueck = f["inbound"]["departureDate"][:16]
                if nach not in ziele:
                    continue  # z. B. Mallorca/Kanaren
                if not erlaubt(cfg, date.fromisoformat(hin[:10]), date.fromisoformat(rueck[:10])):
                    continue
                angebote.append({
                    "quelle": "Ryanair",
                    "von": von, "nach": nach, "hin": hin, "rueck": rueck,
                    "preis": round(f["summary"]["price"]["value"], 2),
                    "airline": "Ryanair", "direkt": True, "gecacht": False,
                    "link": (
                        "https://www.ryanair.com/de/de/trip/flights/select?adults=1&teens=0&children=0&infants=0"
                        f"&dateOut={hin[:10]}&dateIn={rueck[:10]}&isReturn=true"
                        f"&originIata={von}&destinationIata={nach}"
                    ),
                })
            time.sleep(0.4)  # freundlich bleiben
    return angebote


# ----------------------------------------------------------------------------
# 2) Aviasales / Travelpayouts – viele Airlines (Eurowings, Vueling, Condor ...)
#    Preise kommen aus einem Zwischenspeicher (2–7 Tage alt) -> "gecacht"
# ----------------------------------------------------------------------------

def aviasales(cfg, token):
    if not token:
        print("  Aviasales: kein TRAVELPAYOUTS_TOKEN gesetzt – übersprungen")
        return []
    url = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
    ziele = set(cfg["ziele"])
    start, ende = date.fromisoformat(cfg["von_datum"]), date.fromisoformat(cfg["bis_datum"])
    monate, d = [], date(start.year, start.month, 1)
    while d <= ende:
        if (d.year, d.month) >= (date.today().year, date.today().month):
            monate.append(d.strftime("%Y-%m"))
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)

    angebote = []
    for von in cfg["abflughaefen"]:
        for monat in monate:
            params = {
                "origin": von, "departure_at": monat, "one_way": "false",
                "direct": str(cfg["nur_direktfluege"]).lower(), "currency": "eur",
                "sorting": "price", "unique": "false", "limit": 1000, "market": "de",
                "token": token,
            }
            try:
                daten = _get(url, params)
            except Exception as e:
                print(f"  Aviasales {von} {monat}: Fehler {e}")
                continue
            for f in daten.get("data", []):
                nach = f.get("destination_airport") or f.get("destination")
                if nach not in ziele and f.get("destination") not in ziele:
                    continue
                if not f.get("return_at") or f.get("price", 9999) > cfg["max_preis"]:
                    continue
                hin, rueck = f["departure_at"][:16], f["return_at"][:16]
                if not erlaubt(cfg, date.fromisoformat(hin[:10]), date.fromisoformat(rueck[:10])):
                    continue
                angebote.append({
                    "quelle": "Aviasales",
                    "von": f.get("origin_airport") or von, "nach": nach if nach in ziele else f["destination"],
                    "hin": hin, "rueck": rueck, "preis": float(f["price"]),
                    "airline": f.get("airline", "?"),
                    "direkt": f.get("transfers", 0) == 0 and f.get("return_transfers", 0) == 0,
                    "gecacht": True,
                    "link": "https://www.aviasales.com" + f.get("link", ""),
                })
            time.sleep(0.3)
    return angebote


# ----------------------------------------------------------------------------
# 3) Google Flights über SerpApi – alle Airlines, live, aber nur ~8 Suchen/Tag
#    Wird nur für die Prioritäts-Ziele (Valencia, Málaga) genutzt.
# ----------------------------------------------------------------------------

def google_flights_termine(cfg, andere_angebote, zustand):
    """Wählt die Wochenenden aus, die heute bei Google Flights geprüft werden."""
    budget = cfg["google_flights_pro_tag"]
    prio = set(cfg["prioritaet"])
    termine = []

    # a) Bis zur Hälfte des Budgets: die günstigsten Funde der anderen Quellen gegenprüfen
    kandidaten = sorted(
        (a for a in andere_angebote if a["nach"] in prio),
        key=lambda a: a["preis"],
    )
    for a in kandidaten:
        t = (a["hin"][:10], a["rueck"][:10])
        if t not in termine:
            termine.append(t)
        if len(termine) >= budget // 2:
            break

    # b) Rest: der Reihe nach alle Wochenenden durchgehen (Fr→So und Fr→Mo)
    alle = []
    for do, mo in wochenenden(cfg):
        fr, so = mo - timedelta(days=3), mo - timedelta(days=1)
        for hin, rueck in ((fr, so), (fr, mo)):
            if hin > date.today() and erlaubt(cfg, hin, rueck):
                alle.append((hin.isoformat(), rueck.isoformat()))
    zeiger = zustand.get("gf_zeiger", 0)
    while len(termine) < budget and alle:
        t = alle[zeiger % len(alle)]
        zeiger += 1
        if t not in termine:
            termine.append(t)
        if zeiger > zustand.get("gf_zeiger", 0) + len(alle):
            break
    zustand["gf_zeiger"] = zeiger % max(len(alle), 1)
    return termine


def google_flights(cfg, api_key, termine):
    if not api_key:
        print("  Google Flights: kein SERPAPI_KEY gesetzt – übersprungen")
        return []
    angebote = []
    for hin, rueck in termine:
        params = {
            "engine": "google_flights",
            "departure_id": ",".join(cfg["abflughaefen"]),
            "arrival_id": ",".join(cfg["prioritaet"]),
            "outbound_date": hin, "return_date": rueck, "type": 1,
            "currency": "EUR", "hl": "de", "gl": "de", "adults": 1,
            "api_key": api_key,
        }
        if cfg["nur_direktfluege"]:
            params["stops"] = 1  # 1 = nur Nonstop
        try:
            daten = _get("https://serpapi.com/search.json", params, versuche=1)
        except Exception as e:
            print(f"  Google Flights {hin}: Fehler {e}")
            continue
        link = daten.get("search_metadata", {}).get("google_flights_url", "https://www.google.com/travel/flights")
        for f in daten.get("best_flights", []) + daten.get("other_flights", []):
            if not f.get("price") or f["price"] > cfg["max_preis"]:
                continue
            legs = f.get("flights", [])
            if not legs:
                continue
            angebote.append({
                "quelle": "Google Flights",
                "von": legs[0]["departure_airport"]["id"],
                "nach": legs[-1]["arrival_airport"]["id"],
                "hin": legs[0]["departure_airport"].get("time", hin).replace(" ", "T")[:16],
                "rueck": rueck, "preis": float(f["price"]),
                "airline": legs[0].get("airline", "?"),
                "direkt": len(legs) == 1, "gecacht": False, "link": link,
            })
    return angebote
