"""
Flug-Wächter: sucht günstige Wochenend-Flüge nach Spanien und schickt Push-Nachrichten.

Aufruf:
    python waechter.py              -> normaler Lauf (sucht + benachrichtigt)
    python waechter.py --probe      -> sucht, zeigt Ergebnisse an, schickt NICHTS
    python waechter.py --testpush   -> schickt nur eine Test-Nachricht ans Handy

Geheime Schlüssel kommen aus Umgebungsvariablen (bei GitHub: "Secrets"):
    NTFY_TOPIC, TRAVELPAYOUTS_TOKEN, SERPAPI_KEY
"""

import json
import os
import sys
from datetime import date
from pathlib import Path

import requests
import yaml

import quellen

ORDNER = Path(__file__).parent
ZUSTAND_DATEI = ORDNER / "zustand.json"
TAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
FLUGHAFEN_NAMEN = {
    "STR": "Stuttgart", "FKB": "Karlsruhe/Baden-Baden", "FMM": "Memmingen",
    "FDH": "Friedrichshafen", "FRA": "Frankfurt", "HHN": "Frankfurt-Hahn",
}


# ----------------------------------------------------------------------------
# Zustand (was wurde schon gemeldet?) – wird in zustand.json gespeichert
# ----------------------------------------------------------------------------

def lade_zustand():
    if ZUSTAND_DATEI.exists():
        return json.loads(ZUSTAND_DATEI.read_text(encoding="utf-8"))
    return {"gemeldet": {}, "gf_zeiger": 0}


def speichere_zustand(z):
    heute = date.today().isoformat()
    # vergangene Flüge vergessen, damit die Datei klein bleibt
    z["gemeldet"] = {k: v for k, v in z["gemeldet"].items() if k.split("|")[2] >= heute}
    ZUSTAND_DATEI.write_text(json.dumps(z, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")


# ----------------------------------------------------------------------------
# Auswerten
# ----------------------------------------------------------------------------

def schluessel(a):
    return f"{a['von']}|{a['nach']}|{a['hin'][:10]}|{a['rueck'][:10]}"


def bestes_pro_reise(angebote):
    """Gleiche Reise von mehreren Quellen -> nur das günstigste behalten (Live-Preis gewinnt bei Gleichstand)."""
    beste = {}
    for a in angebote:
        k = schluessel(a)
        if k not in beste or (a["preis"], a["gecacht"]) < (beste[k]["preis"], beste[k]["gecacht"]):
            beste[k] = a
    return list(beste.values())


def urlaubstage(a):
    hin, rueck = date.fromisoformat(a["hin"][:10]), date.fromisoformat(a["rueck"][:10])
    return sum(1 for i in range((rueck - hin).days + 1) if date.fromordinal(hin.toordinal() + i).weekday() < 5)


def datum_text(s):
    d = date.fromisoformat(s[:10])
    txt = f"{TAGE[d.weekday()]} {d.day:02d}.{d.month:02d}."
    if len(s) > 10:
        txt += f" {s[11:16]}"
    return txt


# Gepäck-Regeln im günstigsten Tarif (Richtwerte 2026, Preise je Strecke, früh online gebucht).
# Die echten Preise schwanken je nach Flug – im Buchungslink sieht man sie genau.
GEPAECK = {
    "Ryanair":   {"klein": "40×30×20", "trolley": "10 kg ca. 12–36 €", "koffer": "20 kg ca. 21–60 €", "trolley_ab": 12},
    "Eurowings": {"klein": "40×30×25", "trolley": "8 kg ab ca. 18 €",   "koffer": "23 kg ab ca. 17 €", "trolley_ab": 18},
    "Vueling":   {"klein": "40×30×20", "trolley": "10 kg ca. 10–59 €",  "koffer": "20 kg ab ca. 14 €", "trolley_ab": 10},
}
AIRLINE_CODES = {"FR": "Ryanair", "RK": "Ryanair", "EW": "Eurowings", "VY": "Vueling", "DE": "Condor",
                 "LH": "Lufthansa", "V7": "Volotea", "U2": "easyJet", "W6": "Wizz Air", "IB": "Iberia",
                 "UX": "Air Europa", "I2": "Iberia Express", "LX": "Swiss"}


def airline_name(a):
    name = a.get("airline") or "?"
    return AIRLINE_CODES.get(name, name)


def gepaeck_text(a):
    """Liefert (Gepäck-Zeile, Mindest-Aufpreis für Trolley hin+zurück oder None)."""
    name = airline_name(a)
    g = next((v for k, v in GEPAECK.items() if k.lower() in name.lower()), None)
    if not g:
        return "🧳 Gepäck: kleine Tasche meist inkl., Trolley/Koffer je nach Tarif – im Link prüfen", None
    return (f"🧳 Kleine Tasche ({g['klein']}) inkl.\n"
            f"   Trolley {g['trolley']} · Koffer {g['koffer']} (je Strecke)"), 2 * g["trolley_ab"]


def zeile(cfg, a, kurz=False):
    stadt = cfg["ziele"].get(a["nach"], a["nach"])
    ab = FLUGHAFEN_NAMEN.get(a["von"], a["von"])
    airline = airline_name(a)
    if kurz:
        return (f"• {a['preis']:.0f} € {stadt} ab {ab}: {datum_text(a['hin'])} → {datum_text(a['rueck'])}"
                f" ({airline})\n  {a['link']}")
    ut = urlaubstage(a)
    naechte = (date.fromisoformat(a["rueck"][:10]) - date.fromisoformat(a["hin"][:10])).days
    gep, aufpreis = gepaeck_text(a)
    zeilen = [
        f"🛫 Hin:      {datum_text(a['hin'])} ab {ab}",
        f"🛬 Zurück: {datum_text(a['rueck'])}",
        f"🌙 {naechte} Nächte · bis {ut} Urlaubstag{'e' if ut != 1 else ''}",
        f"✈️ {airline} · {'Direktflug' if a['direkt'] else 'mit Umstieg'}",
        gep,
    ]
    if aufpreis:
        zeilen.append(f"💶 Mit Trolley ab ca. {a['preis'] + aufpreis:.0f} € gesamt")
    if a["gecacht"]:
        zeilen.append("⚠️ Preis kann ein paar Tage alt sein – bitte prüfen")
    zeilen.append(f"🔗 {a['link']}")
    zeilen.append(f"(gefunden über {a['quelle']})")
    return "\n".join(zeilen)


# ----------------------------------------------------------------------------
# Benachrichtigung über ntfy (kostenlose Push-App)
# ----------------------------------------------------------------------------

def push(topic, titel, text, prio=3, link=None, tags=("airplane",), knoepfe=None):
    """knoepfe: Liste von (Beschriftung, URL) – ntfy erlaubt max. 3 Knöpfe."""
    daten = {"topic": topic, "title": titel, "message": text, "priority": prio, "tags": list(tags)}
    if link:
        daten["click"] = link
        knoepfe = [("Zum Angebot", link)] + list(knoepfe or [])
    if knoepfe:
        daten["actions"] = [{"action": "view", "label": l[:40], "url": u} for l, u in knoepfe[:3]]
    r = requests.post("https://ntfy.sh/", json=daten, timeout=20)
    r.raise_for_status()


def sammel_push(cfg, topic, titel, liste, prio=3):
    """Mehrere Angebote in einer Nachricht – jedes mit Link, die Top 3 zusätzlich als Knopf."""
    text = "\n".join(zeile(cfg, a, kurz=True) for a in liste[:10])
    if len(liste) > 10:
        text += f"\n… und {len(liste) - 10} weitere"
    knoepfe = [(f"{a['preis']:.0f} € {cfg['ziele'].get(a['nach'], a['nach'])} {datum_text(a['hin'])[:9]}", a["link"])
               for a in liste[:3]]
    push(topic, titel, text, prio=prio, knoepfe=knoepfe)


# ----------------------------------------------------------------------------
# Hauptprogramm
# ----------------------------------------------------------------------------

def main():
    probe = "--probe" in sys.argv
    cfg = yaml.safe_load((ORDNER / "config.yaml").read_text(encoding="utf-8"))
    topic = os.environ.get("NTFY_TOPIC", "").strip()

    if "--testpush" in sys.argv:
        push(topic, "Flug-Wächter läuft ✅", "Wenn du das liest, kommen die Benachrichtigungen an.")
        print("Test-Nachricht geschickt.")
        return

    if not topic and not probe:
        sys.exit("Fehler: NTFY_TOPIC ist nicht gesetzt.")

    zustand = lade_zustand()
    alle, fehlerhafte_quellen = [], 0

    print("1/3 Ryanair …")
    try:
        r = quellen.ryanair(cfg)
        print(f"    {len(r)} passende Angebote")
        alle += r
    except Exception as e:
        fehlerhafte_quellen += 1
        print(f"    Ryanair komplett fehlgeschlagen: {e}")

    print("2/3 Aviasales …")
    try:
        r = quellen.aviasales(cfg, os.environ.get("TRAVELPAYOUTS_TOKEN", "").strip())
        print(f"    {len(r)} passende Angebote")
        alle += r
    except Exception as e:
        fehlerhafte_quellen += 1
        print(f"    Aviasales komplett fehlgeschlagen: {e}")

    print("3/3 Google Flights …")
    try:
        termine = quellen.google_flights_termine(cfg, alle, zustand)
        print(f"    prüfe heute: {termine}")
        r = quellen.google_flights(cfg, os.environ.get("SERPAPI_KEY", "").strip(), termine)
        print(f"    {len(r)} passende Angebote")
        alle += r
    except Exception as e:
        fehlerhafte_quellen += 1
        print(f"    Google Flights komplett fehlgeschlagen: {e}")

    angebote = sorted(bestes_pro_reise(alle), key=lambda a: a["preis"])
    print(f"\nInsgesamt {len(angebote)} Wochenend-Reisen unter {cfg['max_preis']} €")

    # Neu oder deutlich billiger geworden?
    neu = []
    for a in angebote:
        alt = zustand["gemeldet"].get(schluessel(a))
        if alt is None or a["preis"] <= alt - cfg["erneut_melden_ab_ersparnis"]:
            neu.append(a)

    def sofort(a):
        return a["nach"] in cfg["prioritaet"] or a["preis"] < cfg.get("sofort_melden_unter", 0)

    prio = [a for a in neu if sofort(a)]
    rest = [a for a in neu if not sofort(a)]
    print(f"Neu: {len(prio)} Sofort-Meldungen (Lieblingsziel oder unter "
          f"{cfg.get('sofort_melden_unter', 0)} €), {len(rest)} für die Sammel-Nachricht\n")

    for a in angebote[:25]:
        print("  " + zeile(cfg, a, kurz=True))

    if probe:
        print("\n(Probelauf – keine Nachrichten verschickt, nichts gespeichert)")
        return

    # Allererster Lauf: nicht mit 100 Nachrichten fluten, sondern eine Übersicht schicken
    if not zustand.get("gestartet"):
        zustand["gestartet"] = date.today().isoformat()
        if angebote:
            sammel_push(cfg, topic, f"Flug-Wächter gestartet: {len(angebote)} Deals gefunden", angebote)
        else:
            push(topic, "Flug-Wächter gestartet", "Gerade nichts unter dem Limit – ich melde mich.")
        prio, rest = [], []

    # Sofort-Meldungen: je Reise eine eigene Nachricht (max. 8 pro Lauf, günstigste zuerst)
    for a in prio[:8]:
        stadt = cfg["ziele"].get(a["nach"], a["nach"])
        knaller = a["preis"] < cfg.get("sofort_melden_unter", 0)
        titel = f"{'💥 Knaller' if knaller else '🔥'} {stadt} für {a['preis']:.0f} €"
        push(topic, titel, zeile(cfg, a), prio=5 if knaller else 4, link=a["link"])
    # was wegen des Limits nicht einzeln rausging, kommt in die Sammel-Nachricht
    rest = prio[8:] + rest

    # Andere Städte: eine Sammel-Nachricht
    if rest:
        sammel_push(cfg, topic, f"✈️ {len(rest)} neue Wochenend-Deals in Spanien", rest)

    for a in neu:
        zustand["gemeldet"][schluessel(a)] = a["preis"]
    speichere_zustand(zustand)

    if fehlerhafte_quellen == 3:
        sys.exit("Alle Quellen sind fehlgeschlagen.")


if __name__ == "__main__":
    main()
