# Platzhalter-Prüfung: bestehendes Verhalten und Abschlussstand

## Status und Umfang

Stand: 2026-12-01. Die beschriebene Platzhalter-Prüfung einschließlich
Kontaktmarkern, eindeutig lokalisierbaren Feldadressen und Integrationstests ist im aktuellen
Arbeitsstand bereits vorhanden. Diese Spec dokumentiert den bestehenden Vertrag;
sie ist kein Auftrag für eine erneute Implementierung.

Die Korrektur betrifft ausschließlich dieses Dokument. Vorhandene Änderungen an
anderen Dateien bleiben erhalten. Aus dem lokalen Bestand folgt keine Aussage
darüber, ob die Änderungen bereits veröffentlicht oder zusammengeführt wurden.

## Verifizierter Bestand

- `src/rehearse/checks/placeholders.py` enthält `PlaceholderCheck.run`,
  `TODO_PATTERN` und `_example_com_email`. Die Prüfung erkennt bereits die
  ursprünglichen Muster `(replace)`, `example.org`, `555-010` sowie die unten
  abgegrenzten Kontaktmarker `TODO` und `example.com`.
- Treffer enthalten bereits eine nullbasierte Feldadresse in der Meldung und
  in `evidence.fieldPath`. Die bestehende Bedeutung von `target` bleibt erhalten.
- Der Check heißt `placeholders`, verwendet `status="warn"` und die Dimension
  `completeness`. Warnungen werden wie andere Warnungen mit 0,5 bewertet.
- `tests/test_checks.py` enthält Platzhalterfälle. Zusätzlich bestehen in
  `tests/test_v02_diff_init.py` bereits die Integrationstests
  `test_init_skeleton_reports_four_located_placeholders` und
  `test_init_from_clean_contacts_has_no_placeholder_warning`.
- `README.md` beschreibt Kontaktmarker und Feldadressen bereits in der
  vorhandenen Platzhalterzeile. `CHANGELOG.md` enthält die Erweiterung unter
  „Unreleased“. `docs/designs/DECISIONS.md` hält die Begründungen unter
  „Placeholder contact markers“ bereits fest.
- `ROADMAP.md` führt den ursprünglichen Platzhalterpunkt ausschließlich unter
  „Good first issues“ als „done in 0.2.1“. Unter „Next“ steht kein solcher Punkt;
  der zuvor behauptete Statuswiderspruch besteht nicht.

## Ziel und Nutzerszenario

Ein frisch angelegtes oder kopiertes Runbook kann formal gültig sein und dennoch
Beispielkontakte oder ausdrücklich mit `TODO` markierte Kontaktangaben enthalten.
Die Prüfung meldet diese Reste mit konkreter Feldadresse als Warnung. Der
Reifegrad berücksichtigt sie über die bestehende Bewertung.

Die Syntaxgültigkeit eines Runbooks und die Vollständigkeit seiner tatsächlichen
Kontaktangaben bleiben getrennte Eigenschaften.

## Verhaltensvertrag

### Ursprüngliche Muster

- `(replace)`, `example.org` und `555-010` werden unverändert durch einen
  groß-/kleinschreibungssensitiven Teilzeichenfolgenvergleich erkannt.
- Der Geltungsbereich umfasst `contacts[*].name`, `.email`, `.phone`,
  `owner.name`, `.email` sowie `steps[*].assets[*].target`.
- `555-010` bleibt der enge Skelettmarker. Nicht jede Nummer mit `555` ist ein
  Treffer; vorhandene Demowerte mit `555-014` bleiben davon unberührt.

### Kontaktmarker

- `TODO` wird ohne Beachtung der Großschreibung als eigenständiges Wort gemäß
  `\bTODO\b` erkannt: in `contacts[*].name`, `.role`, `.email`, `.phone` sowie
  `owner.name`, `.email`, `.team`.
- `TODO: Kontakt ergänzen`, `todo` und `ToDo` treffen; `Todora` und `methodology`
  treffen nicht. Fehlende optionale Angaben werden übersprungen.
- `example.com` wird ausschließlich im Domainteil von Kontakt- und Owner-E-Mails
  ohne Beachtung der Großschreibung erkannt. Die reservierte Domain selbst und
  ihre Subdomains treffen; `notexample.com` und `example.com.example` nicht.
- Diese neuen Marker gelten nicht für freien Text oder Asset-Ziele. Die
  ursprüngliche Asset-Prüfung bleibt bestehen.

### Findings, Berichte und Bewertung

- Pro betroffenem Feld und erkanntem Muster entsteht ein Finding, nicht pro
  Wiederholung desselben Musters innerhalb eines Feldes.
- Bei Treffern entstehen ausschließlich Platzhalterwarnungen; ohne Treffer
  entsteht genau ein Platzhalter-Pass.
- Meldung und `evidence.fieldPath` nennen dieselbe nullbasierte Feldadresse,
  beispielsweise `owner.email` oder `steps[0].assets[0].target`. YAML-Zeilennummern
  gehören nicht zum Vertrag.
- Indizes unterscheiden gleich benannte Kontakte und gleiche Asset-IDs in
  verschiedenen Schritten. Beim Umsortieren können sich diese Adressen ändern.
- JSON enthält die Adresse strukturiert; Markdown und HTML zeigen sie über die
  Meldung. `target` und die Tabellenstruktur bleiben unverändert.
- Bei alleiniger Bewertung dieses Checks ergeben ausschließlich Warnungen 50,0
  und ein Pass 100,0. Mit weiteren Findings gilt das bestehende gewichtete
  Dimensionsmittel ohne Sonderregel.

## Vorhandene Absicherung und Abnahme

Die folgenden Anforderungen beschreiben den bestehenden Sollzustand, keine neu
anzulegenden Testfälle:

1. Kontakt- und Owner-Felder werden für `TODO` einschließlich Wortgrenzen,
   Groß-/Kleinschreibung und fehlender optionaler Werte geprüft.
2. Exakte `example.com`-Domains und Subdomains werden von ähnlich geschriebenen
   Domains unterschieden. Ursprüngliche Muster und Asset-Treffer bleiben erhalten.
3. Mehrere Muster und gleich benannte Einträge besitzen getrennte Findings mit
   den jeweiligen eindeutig lokalisierbaren Feldadressen. Zwei Muster im selben
   Feld erzeugen zwei Findings mit derselben Feldadresse.
4. `test_init_skeleton_reports_four_located_placeholders` erzeugt das echte
   Standardskelett über `init`, validiert es und prüft es mit festem Datum
   2026-12-01 offline ausschließlich mit `PlaceholderCheck`. Es erwartet genau
   vier Warnungen an `owner.email`, `contacts[0].name`, `contacts[0].email` und
   `contacts[0].phone`, einen Score von 50,0 sowie Feldadressen in JSON, Markdown
   und HTML. Kommentare erzeugen keine zusätzlichen Findings.
5. `test_init_from_clean_contacts_has_no_placeholder_warning` übernimmt über
   `init --from` bereinigte Kontakte und einen Owner ohne optionales Team.
   Validierung und Offline-Prüfung ergeben genau einen Pass und einen Score
   von 100,0. Die Aussage „vier Warnungen“ gilt nicht für diesen bereinigten Fall.

Die vorhandenen Tests und Nachweise wurden für diese Dokumentkorrektur gelesen;
ein neuer Testlauf wird damit nicht behauptet. Für diese Spec sind weder neue
Tests noch Änderungen an bestehenden Tests vorgesehen. Bei einer späteren
Verhaltensänderung bleiben Prüfungen offline und deterministisch; Testdaten
gehören in ein temporäres Testverzeichnis innerhalb des Arbeitsbaums.

## Abgrenzung und Abschlusskriterien

- Nur diese Spec wird korrigiert; keine Code-, Test-, README-, CHANGELOG-,
  Roadmap- oder zusätzlichen Entscheidungsdatei-Änderungen sind erforderlich.
- Kein zweiter Check, kein neues Schema, keine neue Dimension, keine geänderten
  Gewichte oder Exitcodes und keine zusätzlichen Netzwerkzugriffe.
- Keine Ausweitung auf beliebige Beispieldomains oder Telefonnummern und keine
  Änderungen an Syntaxprüfungen, Plattformverhalten oder Workflow-Dateien.
- Keine neue Ersatzfunktion aus anderen Roadmap-Punkten: Für denselben Bereich
  ist aus den geprüften Unterlagen keine weitere kleine offene Lücke belegt.
  Eine solche Erweiterung bedarf einer gesonderten Bestandsaufnahme und Spec.
- Ausschließlich reservierte Beispieldaten und Rollenbezeichnungen; keine
  Secrets, echten Hostnamen, Personendaten oder Organisationsnamen. Keine
  Binärdateien oder Screenshots sind für diese Dokumentkorrektur erforderlich.
- Keine Versions-, Tag-, Release- oder Repository-Einstellungsänderungen.

## Entscheidungen

- **Blocker 1 – Bestandsannahme korrigiert:** `TODO`, `example.com` und
  `evidence.fieldPath` sind bereits vorhanden. Die Spec wird als bestehender
  Abschlussstand geführt; der erneute Implementierungsplan entfällt.
- **Blocker 2 – Interne Verzeichnisangaben entfernt:** Das Dokument enthält
  keine internen Arbeits- oder Cachepfade. Temporäre Testablagen werden nur
  neutral als temporäres Testverzeichnis innerhalb des Arbeitsbaums bezeichnet.
- **Major 3 – Roadmap unverändert:** Der Platzhalterpunkt fehlt unter „Next“
  und ist bereits als erledigt vermerkt. Es gibt keinen Widerspruch zu beheben.
- **Major 4 – Bestehende Integrationstests anerkannt:** Beide benannten Tests
  decken das echte Skelett, bereinigtes `init --from`, Bewertung und
  Berichtsfundstellen bereits ab. Es werden keine doppelten Tests geplant.
- **Major 5 – Bestehende Dokumentation anerkannt:** README, CHANGELOG und
  Entscheidungsnotiz enthalten die Erweiterung bereits. Weitere gleichlautende
  Einträge oder Änderungen an diesen Dateien entfallen.
- **Feldadressen sind Feldreferenzen:** `evidence.fieldPath` lokalisiert das
  betroffene Feld, ist aber keine Finding-ID. Mehrere Muster im selben Feld
  dürfen daher dieselbe Feldadresse tragen.
