# Agent Inbox

[English](README.md) · [简体中文](README.zh-CN.md) · **[Deutsch](README.de.md)**

[Für Windows x64 herunterladen](https://github.com/dunsberg/agent-inbox/releases/latest/download/AgentInbox.exe) · [Screenshots](#screenshots) · [MITNC-1.0](LICENSE)

<a href="docs/screenshots/de-expanded.png"><img align="right" width="32%" src="docs/screenshots/de-expanded.png" alt="Ausgeklappte Ansicht auf Deutsch mit fünf Apps und drei ungelesenen Antworten"></a>

Agent Inbox zeigt die Antworten von **GPT (Codex-Desktop-App)**, **Antigravity**, **Claude Code**, **ZCode**, **Kimi (Desktop-App)**, **Hermes Agent** und **Grok Bot** in einem gemeinsamen Fenster auf dem Windows-Desktop an.

In der **ausgeklappten Ansicht** steht die neueste Antwort jeder App ganz oben. Ungelesene Antworten blinken, ohne den Tastaturfokus zu übernehmen. Klicke auf eine Antwort, um das Gespräch zu öffnen.

In der **Kompaktansicht** siehst du nur die größeren App-Symbole. Ein Punkt und ein pulsierendes Symbol weisen auf ungelesene Antworten hin. Halte die Maus über ein Symbol, um den Namen und die Anzahl der ungelesenen Antworten zu sehen. Mit dem Pfeil in der Titelleiste wechselst du die Ansicht.

<a href="docs/screenshots/de-compact.png"><img width="58%" src="docs/screenshots/de-compact.png" alt="Kompaktansicht auf Deutsch mit je einer ungelesenen Antwort von GPT, Claude Code und Kimi"></a>

[Beide Ansichten auf Deutsch, Englisch und Chinesisch vergleichen](#screenshots)

## Unter Windows starten

1. [Lade AgentInbox.exe herunter](https://github.com/dunsberg/agent-inbox/releases/latest/download/AgentInbox.exe) und speichere die Datei an ihrem endgültigen Speicherort. Die EXE enthält Python, die Benutzeroberfläche, sieben Benachrichtigungstöne und die Hilfsprogramme zum Öffnen der Gespräche. Getestet unter Windows 11 x64.
2. Läuft bereits eine ältere Version, beende sie über das Symbol im Infobereich der Taskleiste. Starte die neue EXE per Doppelklick. Einstellungen und Lesestatus bleiben erhalten.
3. Beim ersten Start ist die Oberfläche auf Englisch eingestellt. Öffne **⋯ → Notification settings** oder wähle **Notification settings** im Kontextmenü des Symbols im Infobereich. Wähle unter **Language** die Option **Deutsch** und klicke auf **Speichern**. Beim Update bleibt die gespeicherte Sprache erhalten.

<br clear="right">

### Sprache

Unter **⋯ → Benachrichtigungen → Sprache** kannst du zwischen **Deutsch**, **English** und **简体中文** wechseln. Der Dialog zeigt die gewählte Sprache sofort an. **Speichern** übernimmt sie für beide Ansichten und das Menü im Infobereich. Die Auswahl bleibt beim nächsten Start erhalten. Mit **Abbrechen** behältst du die bisherige Einstellung. Titel und Antworten bleiben in ihrer Originalsprache.

### Screenshots

Oben siehst du die Kompaktansicht, darunter die ausgeklappte Ansicht. Die Beispielgespräche zeigen in allen drei Sprachen dieselben drei ungelesenen Antworten. Klicke auf ein Bild, um es in voller Größe zu öffnen.

| Deutsch | English | 简体中文 |
| :---: | :---: | :---: |
| [![Kompaktansicht auf Deutsch](docs/screenshots/de-compact.png)](docs/screenshots/de-compact.png) | [![Kompaktansicht auf Englisch](docs/screenshots/en-compact.png)](docs/screenshots/en-compact.png) | [![Kompaktansicht auf vereinfachtem Chinesisch](docs/screenshots/zh-CN-compact.png)](docs/screenshots/zh-CN-compact.png) |
| [![Ausgeklappte Ansicht auf Deutsch](docs/screenshots/de-expanded.png)](docs/screenshots/de-expanded.png) | [![Ausgeklappte Ansicht auf Englisch](docs/screenshots/en-expanded.png)](docs/screenshots/en-expanded.png) | [![Ausgeklappte Ansicht auf vereinfachtem Chinesisch](docs/screenshots/zh-CN-expanded.png)](docs/screenshots/zh-CN-expanded.png) |

### Download überprüfen

Die EXE ist noch nicht digital signiert. Windows kann daher vor einem unbekannten Herausgeber warnen. Führe `Get-FileHash .\AgentInbox.exe` in PowerShell aus und vergleiche das Ergebnis mit der SHA-256-Prüfsumme auf der Downloadseite.

### Auswahlfragen von GPT

Wenn Codex eine Auswahl anfordert, erscheint in der GPT-Gruppe **Bitte auswählen** mit einer Vorschau der Frage. Farbe, Zähler und Ton sind dieselben wie bei einer normalen GPT-Antwort. Ein Klick markiert die Nachricht als gelesen und öffnet das Gespräch. Die Auswahl triffst du in Codex. Für die fertige Antwort erhältst du eine eigene Benachrichtigung.

Agent Inbox erkennt strukturierte Fragen in den lokalen Dateien laufender Codex-Sitzungen und ignoriert gewöhnliche Fortschrittsmeldungen. Bei aktivierter Lesesynchronisierung prüft Windows UI Automation, ob die Frage im aktiven Codex-Fenster eindeutig und wortgleich sichtbar ist. Agent Inbox trifft keine Auswahl. Wird die Frage nicht erkannt, kannst du die Nachricht anklicken. Auch nach deiner Antwort oder dem Ende des Durchgangs wird die Frage als gelesen markiert. Kurzzeitig eingeblendete Fragen können zwischen zwei Prüfungen unbemerkt bleiben.

### Lesestatus synchronisieren

Wenn du ein Gespräch direkt in der jeweiligen App öffnest, erfasst Agent Inbox den neuen Lesestatus bei der nächsten Prüfung. Die betreffenden Antworten hören auf zu blinken, der Zähler wird aktualisiert und der Verlauf bleibt erhalten. Andere Gespräche behalten ihren eigenen Lesestatus. Die Prüfung erfolgt etwa alle 2,5 Sekunden. Wenn du Antworten nur manuell als gelesen markieren möchtest, deaktiviere unter **Benachrichtigungen** die Option **Beim Öffnen in der jeweiligen App als gelesen markieren**.

Die Synchronisierung erfolgt nur in eine Richtung. Agent Inbox ändert den Lesestatus in den anderen Apps nicht. Bei GPT nutzt das Programm die Lesebestätigungen von Codex, bei Antigravity den Zeitpunkt des letzten Aufrufs und bei Claude den Zeitpunkt, zu dem das Gespräch in der Desktop-App den Fokus erhielt. Bleibt das Gespräch während der Antwort im Vordergrund, prüft Agent Inbox zusätzlich, ob der Fenstertitel genau einer lokalen Claude-Sitzung entspricht. Bei ZCode und Kimi leitet es den Lesestatus aus dem Abschlussstatus und der Ungelesen-Markierung ab. Das kann zu Verzögerungen oder Abweichungen führen. Schreibst du in einem Claude-Gespräch, gelten auch die Antworten über deiner Nachricht als gelesen. In reinen Terminalsitzungen von Claude Code ist dies das einzige Anzeichen. Eine Antwort, auf die du dort nicht reagierst, musst du weiterhin im Fenster anklicken. Das gilt auch bei fehlenden Lesedaten.

### Sichtbare Apps auswählen

Unter **Benachrichtigungen** wählst du die gewünschten Apps aus und klickst auf **Speichern**. Anfangs sind alle sieben sichtbar. Für ausgeblendete Apps wird der lokale Verlauf weitergeführt. Ihre Antworten lösen keinen Ton aus und zählen nicht zur Summe der ungelesenen Antworten. Beim Einblenden siehst du wieder, was noch ungelesen ist. Sind alle Apps ausgeblendet, öffnet die verbleibende Schaltfläche die Einstellungen. Auf kleinen Bildschirmen siehst du weniger Zeilen pro Gruppe. Mit dem Mausrad kannst du in jeder Gruppe durch ältere Antworten blättern. Passen nicht alle Gruppen auf den Bildschirm, erreichst du die übrigen mit dem Mausrad über einem App-Namen.

### Töne und Autostart

| App | Standardton |
| --- | --- |
| GPT | Holzklopfen |
| Antigravity | Wassertropfen |
| Claude Code | Gezupfte Saiten |
| ZCode | Tiefe Trommel |
| Kimi | Glaswindspiel |
| Hermes | Zwei Flötentöne |
| Grok | Elektronischer Impuls |

Beim Update bleiben deine bisherigen Töne erhalten, auch wenn mehrere Apps denselben Ton verwenden oder stummgeschaltet sind. Für sieben unterschiedliche Töne klicke unter **Benachrichtigungen** auf **Standardtöne** und dann auf **Speichern**. Nur die Zuordnung der sieben Töne wird zurückgesetzt.

Wähle für jede App einen der sieben Töne oder **Stumm**. Mit **Anhören** spielst du eine Vorschau ab. **Ton bei neuen Antworten** ist standardmäßig aktiviert. **Lautstärke** gilt nur für Agent Inbox. Beim Start bleiben ältere Antworten stumm. Pro Prüfung ertönt für jede App höchstens ein Signal, auch in der Kompaktansicht und bei ausgeblendetem Fenster.

**Bei der Windows-Anmeldung starten** ist standardmäßig deaktiviert. Die Option gilt nur für das aktuelle Benutzerkonto und legt unter `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` den Eintrag `AgentInbox` an. Wenn du die EXE verschiebst, öffne sie am neuen Speicherort und speichere die Einstellungen erneut. Deaktiviere den Autostart, bevor du das Programm löschst.

### Aus dem Quellcode starten (optional)

Getestet unter Windows 11 mit CPython 3.14, jeweils in der 64-Bit-Version. Installiere [Python für Windows](https://www.python.org/downloads/windows/) mit dem Python-Launcher oder füge Python zur Umgebungsvariablen PATH hinzu.

1. Lade den Quellcode als ZIP-Datei herunter und entpacke ihn in einen Ordner mit Schreibrechten.
2. Doppelklicke auf **Start.cmd**. Beim ersten Start wird die virtuelle Umgebung `.venv` angelegt. Das Skript lädt die in `requirements.txt` aufgeführten Pakete herunter. Behalte die Ordnerstruktur bei.
3. Lass Agent Inbox geöffnet und warte in einer unterstützten App auf eine Antwort. Das Programm prüft die lokalen Daten etwa alle 2,5 Sekunden. Beim ersten Verbinden übernimmt es pro App bis zu drei der neuesten Antworten aus den letzten sieben Tagen als bereits gelesen.

Für den manuellen Start öffnest du PowerShell im entpackten Ordner und führst die folgenden Befehle aus.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe -B inbox.pyw
```

### Aus dem Quellcode unter macOS starten (Beta)

Getestet unter macOS 26 auf einem Mac mit Apple-Chip und CPython 3.14. Andere Versionen und Intel-Macs sind nicht getestet, und eine fertige App gibt es noch nicht. Installiere [Python für macOS](https://www.python.org/downloads/macos/), lade den Quellcode als ZIP-Datei herunter und entpacke ihn. Öffne den entpackten Ordner im Terminal und führe die folgenden Befehle aus.

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B inbox.pyw
```

Das Symbol von Agent Inbox liegt in der Menüleiste, nicht im Dock. Mit **Beenden** in seinem Menü stoppst du das Programm. Auch das Schließen des Terminalfensters beendet es. Für den Start ohne Terminal aktivierst du unter **Benachrichtigungen** die Option **Bei der Anmeldung starten**. Sie gilt ab der nächsten Anmeldung.

Einiges funktioniert vorerst anders.

- Chats aus Codex und der Claude-Desktop-App öffnen sich direkt. Bei Antigravity, ZCode, Kimi und Hermes holt ein Klick nur die App nach vorn.
- Der Lesestatus folgt den gespeicherten Daten der Apps. Welcher Chat gerade im Vordergrund ist, erkennt Agent Inbox noch nicht. Manche Antworten und GPT-Fragen bleiben deshalb ungelesen, bis du sie anklickst oder die App deine Ansicht speichert.
- Ein Ton wird übersprungen, wenn er nach 10 Sekunden nicht fertig abgespielt ist. Das kann bei sehr hoher Auslastung des Macs vorkommen. Agent Inbox bittet dich dann, die Audioausgabe zu prüfen, auch wenn sie funktioniert. Die Antwort selbst erscheint trotzdem.

Verlauf und Einstellungen liegen in `~/Library/Application Support/AgentInbox`.

## Bedienung

Agent Inbox läuft im Infobereich der Windows-Taskleiste ohne eigene Schaltfläche. Ein Klick auf das Symbol holt das Fenster zurück. Per Rechtsklick öffnest du die Einstellungen oder wählst **Beenden**. Du kannst die EXE auch erneut starten, um das Fenster einzublenden.

**Symbol dauerhaft anzeigen.** Klicke neben der Uhr auf **∧** und ziehe das Symbol mit den drei farbigen Balken in den sichtbaren Bereich. Fehlt der Pfeil unter Windows 11, aktiviere **Agent Inbox for Windows** unter **Einstellungen → Personalisierung → Taskleiste → Andere Taskleistensymbole**.

| Aktion | Ergebnis |
| --- | --- |
| Auf eine Antwort klicken | Markiert nur diese Antwort als gelesen und versucht, das Gespräch zu öffnen. |
| Auf das App-Symbol oder die Gruppenüberschrift klicken | Markiert die ganze Gruppe als gelesen und öffnet das Gespräch mit der neuesten ungelesenen Antwort. Ist alles gelesen, öffnet sich die neueste Antwort. |
| Mauszeiger über eine Antwort bewegen, scrollen oder rechtsklicken | Zeigt eine längere Vorschau, blättert durch den Verlauf oder öffnet das Menü zum Kopieren des Titels. |
| Titelleiste ziehen, Stecknadel oder Pfeil anklicken | Verschiebt das Fenster, hält es im Vordergrund oder wechselt die Ansicht. |
| Auf × klicken | Blendet das Fenster aus. Mit **Beenden** im Menü des Infobereichs stoppst du die Überwachung. |

## Unterstützte Apps und Einschränkungen

Agent Inbox liest lokale Anwendungsdaten. Es benötigt weder API-Schlüssel noch Zugriff auf den Windows-Benachrichtigungsverlauf. Jede Quelle arbeitet unabhängig. Fehlt eine App oder hat sich ihr Datenformat geändert, kann die Gruppe **Lesefehler** anzeigen.

| Quelle | Auslöser der Benachrichtigung | Öffnen des Gesprächs |
| --- | --- | --- |
| GPT | Eine Auswahlfrage in einer laufenden Codex-Sitzung oder eine fertige Antwort | Öffnet das Gespräch über den registrierten Codex-Link. ChatGPT Classic und Browser-Chats werden nicht unterstützt. |
| Antigravity | Das Hauptgespräch ist wieder im Leerlauf und die letzte Antwort wurde indexiert. | Ein PowerShell-Skript wählt über Windows UI Automation den passenden Link in der Seitenleiste aus. Lass die Seitenleiste geöffnet. Bei geschlossenem Agent Inbox können mehrere Antworten im selben Gespräch zu einer Meldung zusammengefasst werden. |
| Claude Code | Eine Textantwort mit `end_turn` im Projektprotokoll | Desktop-Sitzungen öffnen sich über einen Claude-Link. Für reine Terminalsitzungen kannst du per Rechtsklick den Befehl zum Fortsetzen kopieren und im ursprünglichen Projektordner ausführen. |
| ZCode | Die letzte Textantwort einer abgeschlossenen interaktiven Desktop-Sitzung in der lokalen CLI-Datenbank | Öffnet ZCode und sucht in der Seitenleiste nach einem eindeutigen Titel. |
| Kimi | Eine abgeschlossene Antwort des Hauptagenten in einer lokal erfassten Kimi-Code-Sitzung der Desktop-App | Öffnet Kimi und sucht in der Seitenleiste nach einem eindeutigen Titel. Browser-Chats und die eigenständige Kimi CLI werden nicht unterstützt. |
| Hermes | Abgeschlossene Antworten in lokalen Desktop-Sitzungen. Der Lesestatus folgt der gespeicherten Lesezeit, sofern verfügbar. | Öffnet die Sitzung über `hermes://open/`. |
| Grok | Eine neue Nachricht eines Bots in der Desktop-App Grok Bot, mit Namen und Kopf des Bots. Mehrere Nachrichten innerhalb einer Prüfung erscheinen als die neueste. In Grok stummgeschaltete oder ausgeblendete Bots melden sich nicht. Gelesen wird nur das in Grok Bot angemeldete Konto. Nach einem Kontowechsel bleiben frühere Nachrichten im Verlauf. Der Lesestatus folgt der letzten Ansicht des Bots. | Öffnet den Bot über `grokbot://app/v1/agent`. Grok CLI, grok.com und der Cursor-Editor gehören nicht dazu. Bisher nur unter macOS getestet. |

Agent Inbox speichert Symbole unter %LOCALAPPDATA%\AgentInbox\icons. Ersetze die entsprechende Datei (GPT.ico, Antigravity.ico, Claude.ico, ZCode.ico, Kimi.ico, Hermes.ico, Grok.ico) und starte Agent Inbox neu. Fehlende Symbole werden nach Möglichkeit aus installierten Apps ausgelesen.

Für ein eigenes Symbol im Fenster von Agent Inbox und im Hermes-Fenster der Store-Version sowie auf dessen Taskleistenschaltfläche speichere eine ICO-Datei unter `%LOCALAPPDATA%\AgentInbox\icons\Hermes.ico` und starte Agent Inbox neu. Das installierte Paket bleibt unverändert.

Lass bei ZCode und Kimi die Seitenleiste geöffnet. Fehlt ein Titel oder kommt er mehrfach vor, wählt das Hilfsprogramm kein Gespräch aus. Die Integration hängt von den installierten Versionen und lokalen Datenformaten ab. Ein Klick markiert die Antwort auch dann als gelesen, wenn nur die App in den Vordergrund kommt. Suche in diesem Fall nach dem Gesprächstitel. Agent Inbox ist ein unabhängiges Projekt.

## Datenschutz und Deinstallation

Agent Inbox liest Daten an folgenden lokalen Speicherorten.

- `~\.codex`
- `~\.gemini\antigravity`
- `~\.claude\projects`
- `%APPDATA%\Claude\claude-code-sessions`
- `%LOCALAPPDATA%\hermes\state.db`
- `%APPDATA%\Grok Bot\sand-client-persistence`
- `%APPDATA%\Grok Bot\roster-avatars`
- `~\.zcode\cli\db`
- `~\.zcode\v2\tasks-index.sqlite`
- `%APPDATA%\kimi-desktop\daimon-share\daimon`
- `%APPDATA%\kimi-desktop\kimi-agent`

Gesprächs-IDs, Titel, Vorschauen mit bis zu 220 Zeichen, Zeitstempel und Lesestatus liegen **im Klartext** unter `%LOCALAPPDATA%\AgentInbox\inbox.sqlite`. In der Regel bleiben die letzten 100 Einträge pro App sowie ältere ungelesene Antworten erhalten. Personen mit Zugriff auf dein Windows-Profil können diese Daten möglicherweise einsehen. Agent Inbox lädt keine Gespräche hoch. Füge öffentlichen Fehlerberichten keine Datenbanken, Gesprächsprotokolle oder privaten Screenshots bei.

Um den Verlauf zurückzusetzen, beende das Programm und lösche nur `inbox.sqlite`. Zur Deinstallation deaktiviere den Autostart, beende das Programm und lösche die EXE oder den entpackten Quellcodeordner. Einstellungen und Verlauf bleiben im Datenordner, bis du sie separat entfernst.

## Richtlinie zur Codesignatur

Die aktuelle Windows-Version ist nicht signiert. Die SHA-256-Prüfsumme bestätigt die Integrität der Datei, gibt aber keine Auskunft über die Identität des Herausgebers. [dunsberg](https://github.com/dunsberg) pflegt das Repository und prüft die Veröffentlichungen. Der [Windows-Build](.github/workflows/windows.yml) läuft auf von GitHub gehosteten Windows-Systemen und erzeugt eine herunterladbare Datei. Derzeit wird kein Zertifikat angefordert oder verwendet. Angaben zur Datenverarbeitung findest du unter [Datenschutz und Deinstallation](#datenschutz-und-deinstallation).

## Entwicklung

Mit `python -B -m unittest -v` prüfst du anhand von Testdaten das Einlesen von Antworten, die Synchronisierung des Lesestatus, den Sprachwechsel und das Speichern der Einstellungen. Unter Windows prüft `.\Start.cmd --check` die Installation und die Modulimporte, ohne das Fenster zu öffnen. Der Zugriff auf echte Datenbanken und das Öffnen von Gesprächen müssen separat getestet werden.

Um die EXE für Windows x64 zu erstellen, installiere die festgelegten Paketversionen in einer neuen 64-Bit-Python-Umgebung. Getestet mit CPython 3.14.2.

```powershell
python -m pip install pyinstaller==6.22.3
python -B build_windows.py
```

Die fertige Datei liegt unter `dist\AgentInbox.exe`. Weitere Informationen findest du in den [Hinweisen zu Drittanbietern und Bibliotheken](THIRD_PARTY.md).

Der Quellcode steht unter der [MITNC-1.0](LICENSE). Für die Abhängigkeiten gelten die jeweiligen Lizenzen. Die App-Symbole werden zur Laufzeit aus den lokal installierten Programmen geladen.
