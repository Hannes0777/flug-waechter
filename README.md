# ✈️ Flug-Wächter – günstige Wochenenden in Spanien 2027

Der Wächter sucht jeden Morgen automatisch nach Hin- und Rückflügen
**unter 120 € pro Person** zu Städten auf dem spanischen Festland. Er läuft kostenlos in der Cloud
(GitHub Actions), dein PC muss also nicht an sein.

| Was | Einstellung |
|---|---|
| Abflug | Stuttgart, Karlsruhe/Baden-Baden, Memmingen, Friedrichshafen, Frankfurt, Frankfurt-Hahn |
| Reisetage | Hinflug Do/Fr/Sa, Rückflug So/Mo, 2–4 Nächte → das Wochenende ist immer drin |
| Lieblingsziele | **Valencia & Málaga** → eigener 🔥-Push sofort + Live-Check bei Google Flights |
| Knaller unter 70 € | 💥-Push sofort, egal welche Stadt (einstellbar: `sofort_melden_unter`) |
| Andere Städte | Sammel-Nachricht mit allen neuen Deals |
| Quellen | Ryanair (live), Aviasales (viele Airlines, Preise bis zu ein paar Tage alt), Google Flights (live) |

Du bekommst eine Nachricht nur, wenn ein Flug **neu** auftaucht oder **mind. 5 € billiger** wird.
Beim allerersten Lauf kommt stattdessen eine einzige Übersicht.

---

## Einrichtung (ca. 20 Minuten, einmalig)

### 1. ntfy aufs Handy (Push-Nachrichten)
1. App **ntfy** installieren (iPhone & Android, kostenlos).
2. In der App auf **+** tippen und ein Thema abonnieren, das keiner erraten kann,
   z. B. `hannes-fluege-7k3p9x`. **Den Namen merken**, das ist dein `NTFY_TOPIC`.

> Jeder, der den Namen kennt, könnte mitlesen. Nimm also etwas Zufälliges.

### 2. Travelpayouts-Token (für Aviasales)
1. Auf <https://www.travelpayouts.com> kostenlos registrieren.
2. Im Dashboard das Programm **Aviasales** verbinden („Join“).
3. Unter **Profil → API token** (bzw. „Developers / API“) den Token kopieren.
   Das ist dein `TRAVELPAYOUTS_TOKEN`.

### 3. SerpApi-Key (für Google Flights)
1. Auf <https://serpapi.com> kostenlos registrieren (Free-Plan: 250 Suchen/Monat).
2. Unter **Dashboard → Your Private API Key** den Key kopieren. Das ist dein `SERPAPI_KEY`.

### 4. GitHub einrichten
1. Auf <https://github.com> einen Account anlegen (falls nicht vorhanden).
2. Oben rechts **+ → New repository**, Name z. B. `flug-waechter`, **Private** auswählen, erstellen.
3. Auf der leeren Repo-Seite **„uploading an existing file“** klicken und **den Inhalt
   dieses Ordners** hochladen (alle Dateien, auch den Ordner `.github`).
   *Tipp:* Der Ordner `.github` ist auf manchen PCs versteckt. Unter Windows im Explorer
   „Ansicht → Ausgeblendete Elemente“ anhaken, dann alles markieren und ins Browserfenster ziehen.
   Falls `.github` trotzdem fehlt: **Add file → Create new file**, als Namen
   `.github/workflows/flug-waechter.yml` eintippen und den Inhalt der gleichnamigen Datei hineinkopieren.
4. **Settings → Secrets and variables → Actions → New repository secret**. Drei Secrets anlegen:
   - `NTFY_TOPIC` → dein Thema aus Schritt 1
   - `TRAVELPAYOUTS_TOKEN` → Token aus Schritt 2
   - `SERPAPI_KEY` → Key aus Schritt 3
5. **Actions**-Tab öffnen → falls gefragt, Workflows aktivieren → links **Flug-Wächter** →
   **Run workflow**. Nach ein paar Minuten sollte die Start-Nachricht auf dem Handy sein. 🎉

Ab dann läuft er jeden Morgen gegen 6 Uhr von selbst.

---

## Anpassen

Alles steht in **`config.yaml`** (auf GitHub die Datei anklicken → Stift-Symbol → ändern → „Commit changes“):

- `max_preis`: Preisgrenze
- `abflughaefen`: Flughäfen hinzufügen/entfernen (z. B. `BSL` für Basel, `MUC` für München)
- `hinflug_tage` / `rueckflug_tage`: z. B. nur `[Fr]` und `[So]` für 0 Urlaubstage
- `nur_direktfluege`: `false`, wenn Umsteigen ok ist
- `prioritaet`: Lieblingsziele (z. B. `[VLC, AGP, SVQ]` für Sevilla dazu)

## Gut zu wissen

- **„Preis bitte prüfen“**: Aviasales-Preise stammen aus einem Zwischenspeicher und können ein paar Tage alt sein.
  Ryanair und Google Flights sind live.
- **Gepäck**: Die Preise gelten ohne Koffer. Bei Ryanair ist nur ein kleiner Rucksack dabei.
- **Ryanair-Flugplan**: Weit in die Zukunft sind oft noch nicht alle Flüge buchbar. Der Wächter findet sie,
  sobald sie freigeschaltet werden.
- **Skyscanner** lässt keine privaten Programme an seine Daten. Wenn du willst, stell dort zusätzlich
  per Hand einen Preisalarm für Valencia und Málaga ein.
- GitHub pausiert geplante Abläufe nach 60 Tagen ohne Aktivität im Repo. Weil der Wächter `zustand.json`
  regelmäßig speichert, passiert das normalerweise nicht. Falls doch: Actions → Flug-Wächter → „Enable workflow“.

## Lokal testen (optional)

```bash
pip install -r requirements.txt
python waechter.py --probe       # sucht und zeigt Ergebnisse, schickt nichts
NTFY_TOPIC=dein-thema python waechter.py --testpush   # nur Test-Push
```
(Unter Windows statt `NTFY_TOPIC=… python …`: erst `set NTFY_TOPIC=dein-thema`, dann `python waechter.py --testpush`)
