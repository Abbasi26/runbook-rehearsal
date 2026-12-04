# Platzhalter-Prüfung: verbleibende Erkennungslücken

## Ziel und Nutzerszenario
Nach `rehearse init` sollen unersetzte Beispieldaten vor einer Nutzung im Ernstfall
auffallen. Die Warnung nennt das betroffene Feld; sie zählt wie andere Warnungen.
Beispiel: `rehearse check runbooks/restore-app.yaml --offline --output report-out`.
Die Einzelbefunde stehen in `report-out/report.md`, `report.html` und `report.json`.

## Ist-Stand und begründete Ersatzaufgabe
- `src/rehearse/checks/placeholders.py` enthält bereits `PlaceholderCheck`
  (ab Zeile 24) und dessen Methode `run` (ab Zeile 28).
  Der Check heißt `placeholders`, verwendet `completeness` und liefert `warn`.
- `default_checks()` registriert ihn bereits; `STATUS_VALUE` bewertet Warnungen
  mit 0,5. Ein zweiter Check oder eine zusätzliche Score-Regel wäre doppelt.
- Erkannt werden aktuell nur die case-sensitiven Teilstrings `(replace)`,
  `example.org` und `555-010` in `owner.name`, `owner.email`,
  `contacts[*].name`, `.email`, `.phone` und `steps[*].assets[*].target`.
- `tests/test_checks.py` prüft diese Treffer und einen Fall ohne Treffer.
  Der echte Skelett-zu-Bericht-Pfad ist bisher nicht gezielt abgesichert.
- `ROADMAP.md` führt die Prüfung unter „Next“, markiert sie aber zugleich unter
  „Good first issues“ als erledigt. README und CHANGELOG beschreiben den Bestand.
- Ersatzaufgabe im selben offenen „Next“-Bereich: vorhandene Prüfung um
  `example.com`, `TODO` in Kontaktfeldern und eindeutige Feldfundstellen ergänzen;
  das tatsächliche `init`-Skelett durch einen Regressionstest absichern.
  Keine neue Funktion außerhalb dieses Bereichs und keine externe Issue-Abfrage.

## Abgrenzung und Erkennungsregeln
- Den Namen `placeholders`, die Dimension und bestehende Warnungen beibehalten.
- `example.com` zusätzlich zu `example.org` in `owner.name`, `owner.email`,
  `contacts[*].name`, `.email`, `.phone` und `steps[*].assets[*].target`
  als Teilstring erkennen; beide unabhängig von Groß-/Kleinschreibung.
- `TODO` als eigenes Wort, unabhängig von Groß-/Kleinschreibung, in
  `owner.name`, `owner.email`, `owner.team` sowie `contacts[*].name`, `.role`,
  `.email` und `.phone` erkennen. `Todora` und `todo_list` sind keine Treffer.
- `(replace)` als Teilstring in `owner.name`, `owner.email`, `owner.team`,
  `contacts[*].name`, `.role`, `.email`, `.phone` und
  `steps[*].assets[*].target` erkennen, in allen genannten Feldern unabhängig
  von Groß-/Kleinschreibung. Bestehende Owner- und Asset-Treffer bleiben erhalten;
  Owner-Team und Kontaktrolle werden zusätzlich einbezogen.
- Die bestehende Telefonregel `555-010` bleibt unverändert. Nicht jede Zahl mit
  `555` ist ein Skelettrest; insbesondere bleiben bestehende Demo-Werte unberührt.
  Weitere Telefonformate und eine allgemeine Rufnummernklassifizierung entfallen.
- Keine Freitext-, Kommentar- oder Dateiinhaltsprüfung; `TODO` in einer
  Schrittbeschreibung oder einem Asset-Pfad allein löst keine Warnung aus.
- Je Feld und erkanntem Muster höchstens eine Warnung, auch bei Wiederholung.
  Diese bestehende Deduplizierung bleibt unverändert; nur die Felditeration wird
  um weitere Felder und Pfade ergänzt. Groß-/Kleinvarianten desselben Musters
  zählen dabei als ein Muster. Ohne Treffer bleibt genau ein `pass`-Befund erhalten.
- Fundstelle als logischen Feldpfad in Meldung und `evidence.field` ausgeben,
  etwa `contacts[0].email`, `owner.team` oder `steps[0].assets[0].target`.
  Indizes sind nullbasiert; Zeilen-/Spaltennummern sind nicht Bestandteil.
- Bisherige `target`-Zuordnung zu Kontaktname, Eigentümername oder Asset-ID
  erhalten. Keine zusätzlichen vollständigen Kontaktwerte in `evidence` kopieren.
- Keine Änderungen an Schema, Score-Gewichten, Exitcodes, Skelett oder Parsern.
  Keine Änderungen an Abläufen zur Veröffentlichung oder an PowerShell-Dateien.

## Betroffene Dateien und Funktionen
- `src/rehearse/checks/placeholders.py`: Muster und `PlaceholderCheck.run`;
  Felditeration um Rollen/Team und Feldpfade ergänzen, optionale Werte auslassen.
- `tests/test_checks.py`: vorhandene Platzhaltertests erweitern, parametrisierte
  Fixtures für Treffer, Nichttreffer, Wiederholungen und optionale Felder ergänzen.
- `tests/test_v02_diff_init.py`: `render_scaffold` beziehungsweise `main(init)`
  mit `load_runbook`, `validate` und anschließendem Offline-Check verbinden.
- `tests/test_scoring_engine_reports.py`: echte Platzhalterbefunde mit
  `score_findings` und den vorhandenen Berichtsformaten absichern.
- `README.md`: Check-Tabelle knapp erweitern, Nutzen und obigen Aufruf nennen.
- `CHANGELOG.md`: unter „Unreleased“ die Erweiterung statt eines neuen Checks nennen.
- `ROADMAP.md`: widersprüchlichen „Next“-Eintrag präzisieren beziehungsweise abhaken;
  die unbelegte Zuordnung „done in 0.2.1“ durch eine versionsneutrale Aussage
  zum bestehenden Check ersetzen, passend zur Erweiterung unter „Unreleased“.
  Keine Versionsnummern, Tags oder Veröffentlichungen ändern.
- `docs/designs/DECISIONS.md`: kurz Bestandsnutzung, Feldpfade, Token-Grenzen
  und bewusst unveränderte Telefonregel festhalten; Datei besteht noch nicht.
- `engine.py`, `models.py`, `scoring.py`, `report.py`, `scaffold.py` und
  `checks/__init__.py` dienen als Integrationspunkte, benötigen voraussichtlich keine Änderung.

## Schritte
1. Zuerst die neuen, offline und deterministisch laufenden Tests schreiben;
   vor der Erweiterung müssen insbesondere `example.com`, `TODO`, Feldpfade
   und Groß-/Kleinvarianten der bestehenden Muster scheitern.
2. Danach nur den vorhandenen Check erweitern; bestehende Treffer beibehalten.
3. Score- und Berichtstests ergänzen, dann README, CHANGELOG, ROADMAP und
   die kurze Entscheidung nachziehen; Implementierungsdiff unter 300 Codezeilen halten.
4. Gezielte Tests, danach `pytest`, `ruff check .` und
   `pre-commit run --all-files` ausführen. Testdatum fest vorgeben;
   neue Tests ohne Netz, Verzeichnisdienst oder installierten Script-Interpreter.

## Konkrete Testfälle
1. Beide Domain-Muster parametrisiert in jedem dafür freigegebenen Feld prüfen:
   `owner.name`, `owner.email`, `contacts[*].name`, `.email`, `.phone` und
   `steps[*].assets[*].target`. Jeweils `example.org`, `EXAMPLE.ORG`,
   `Example.Org`, `example.com`, `EXAMPLE.COM` und `Example.Com` verwenden:
   genau eine Warnung mit richtigem Feldpfad je Einzelbelegung.
   E-Mail-Felder beispielsweise mit `ops@EXAMPLE.ORG` belegen; die anderen
   Felder enthalten die Domain als Teil eines passenden Wertes. Damit sind
   insbesondere `EXAMPLE.COM` in Nicht-E-Mail-Feldern und `EXAMPLE.ORG`
   in einem Asset-Ziel positiv abgesichert.
2. Parametrisiert `owner.name`, `owner.email`, `owner.team`,
   `contacts[*].name`, `.role`, `.email` und `.phone` mit `TODO`, `todo`,
   `ToDo` und `TODO: ergänzen` belegen: jeweils eine Warnung mit Feldpfad,
   auch für Kontaktrolle und optionales Owner-Team.
3. `Todora`, `todo_list`, `ops@service.example` und fehlende optionale Werte:
   keine neue Warnung; vorhandener Negativtest bleibt erfolgreich. Ebenso lösen
   `example.com` in `owner.team` oder `contacts[0].role` und `555-010` in diesen
   beiden neu betrachteten Feldern keine Warnung aus.
4. `(replace)`, `(REPLACE)` und `(Replace)` parametrisiert in `owner.name`,
   `owner.email`, `owner.team`, `contacts[*].name`, `.role`, `.email`, `.phone`
   und `steps[*].assets[*].target` prüfen: genau eine Warnung mit richtigem
   Feldpfad je Einzelbelegung. Insbesondere `(replace)` im Owner-Namen und
   Owner-Team ausdrücklich absichern. Bestehende Treffer für `example.org`
   und `555-010` bleiben ebenfalls erhalten, jeder mit passender Fundstelle.
5. Zwei gleich benannte Kontakte beziehungsweise gleiche Asset-IDs in zwei
   Schritten: Feldpfade unterscheiden die Treffer eindeutig und deterministisch.
6. Dasselbe Muster zweimal im selben Feld: nur eine Warnung für dieses Muster;
   auch `(replace) (REPLACE)` sowie `example.org EXAMPLE.ORG` liefern jeweils
   nur eine Warnung. Zwei verschiedene Muster im Feld ergeben zwei Warnungen
   in stabiler Reihenfolge.
7. Echtes Skelett mit festem Datum erzeugen und laden: `validate` erfolgreich,
   Standardprüfung offline mit genau vier Platzhalterwarnungen
    (Owner-E-Mail, Kontaktname, Kontakt-E-Mail, Kontakttelefon); Kommentare zählen nicht.
    Der Gesamt-Score dieses Skeletts wird nicht festgeschrieben, da weitere
    Completeness-Befunde in dessen Bewertung eingehen.
8. Alle Skelett-Owner- und Kontaktdaten, einschließlich `owner.email`, durch
   neutrale Werte ersetzen: genau ein Platzhalter-`pass`; kommentierte Beispiele
   und `TODO` außerhalb der Kontaktfelder ignorieren.
9. Nur echte Platzhalterwarnungen bewerten: Score 50,0; ein zusätzlicher
   `completeness`-Pass ergibt bei einer Warnung 75,0. Keine Sondergewichtung.
10. Markdown, HTML und JSON enthalten Warnung und Feldpfad; JSON enthält
    `check=placeholders`, `status=warn` und das neu ergänzte `evidence.field`
    mit demselben logischen Feldpfad wie die Meldung. Keine weiteren Kopien
    vollständiger Kontaktwerte in `evidence` aufnehmen.

## Akzeptanzkriterien und Risiken
- Alle genannten Tests bestehen; tatsächliches Skelett warnt ohne Netzaufrufe.
- Bestehender Check und Score-Vertrag bleiben erhalten; nur neue Treffer kommen hinzu.
- Dokumentation erklärt Nutzen, Aufruf und bewusst enge Grenzen knapp.
- Falschpositive bleiben bei Beispiel-Domains möglich; keine Behauptung vollständiger Erkennung.
- Zusätzliche Warnungen können bestehende Scores senken; CHANGELOG weist darauf hin.
- Indexpfade ändern sich beim Umordnen; bestehende Targets bleiben deshalb stabil.
- Nur reservierte Beispieldomains und Rollenbezeichnungen in neuen Fixtures verwenden;
  keine Secrets, echten Hostnamen, Personendaten oder Namen von Organisationen.

## Entscheidungen
- Major 1 übernommen: Positive parametrisierte Groß-/Kleinvarianten sichern
  beide Domain-Muster und `(replace)` für Owner, Kontakte und Asset-Ziele ab.
  `TODO` wird in sämtlichen dafür freigegebenen Owner- und Kontaktfeldern
  ebenfalls mit Groß-, Klein- und gemischter Schreibweise geprüft.
- Major 2 übernommen: Die Feldliste für `(replace)` ist ausdrücklich festgelegt,
  einschließlich Owner-Name, Owner-E-Mail, optionalem Owner-Team, Kontaktrolle
  und Asset-Zielen. Tests für Owner-Name und Owner-Team verhindern einen
  versehentlichen Verlust der Owner-Erkennung.
- Weitere Klarstellungen übernommen: Klassen- und Methodenverweis präzisiert,
  `evidence.field` als neue Ergänzung beschrieben, widersprüchliche
  Versionszuordnung in der ROADMAP versionsneutral auflösen, Skelett-Score
  nicht festschreiben und bestehende Deduplizierung beibehalten.
- Der bestehende Check bleibt der einzige Integrationspunkt für diese Prüfung;
  Schema, Bewertungsregeln, Skelett und Telefonregel bleiben unverändert.
- Die Review-Präzisierungen werden übernommen: Der bereinigte Skelettfall ersetzt
  ausdrücklich auch `owner.email`; Negativtests halten Domains und Telefonmuster
  aus `owner.team` und Kontaktrollen heraus.
