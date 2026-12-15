# Teil 2: Agenten & Multiagentensysteme

Im ersten Teil war **Claude Desktop** das Programm, das mit dem MCP-Server gesprochen hat.
In diesem Teil bauen wir dieses Programm – den **Harness** – selbst nach. So wird sichtbar, was sonst versteckt passiert:

- Was ist ein **Agent** – und was ist nur das **LLM**?
- Was macht der **Harness**?
- Wo greift der **Mensch** ein?
- Wie arbeiten **mehrere Agenten** zusammen?

## Lernpfad

| Kapitel | Inhalt |
|---|---|
| [1 · Begriffe](../docs/agenten/01_begriffe.md) | LLM, Tool, MCP, Agent, Harness, Workflow vs. Agent |
| [2 · Der Harness](../docs/agenten/02_harness.md) | Agenten-Schleife, Aufgaben des Harness, Rechte im Code |
| [3 · Mensch-Maschine-Schnittstellen](../docs/agenten/03_mensch_maschine.md) | S0–S5, Autonomiestufen, Verantwortung |
| [4 · Multiagentensysteme](../docs/agenten/04_multiagenten.md) | Koordinator & Spezialisten, Muster, Vor- und Nachteile, warum kein A2A |
| [5 · Aufgaben](../docs/agenten/05_aufgaben.md) | vom Rollenspiel bis zum eigenen Agenten-Team |
| [6 · Derselbe Agent in n8n](../docs/agenten/06_n8n.md) | n8n als zweiter Harness (Docker): Workflow vs. Agent, Freigabe per Formular |

## Schnellstart

Voraussetzung: Teil 1 ist eingerichtet (venv aktiv, `schule.db` erstellt). Es werden **keine weiteren Pakete** benötigt.

```powershell
# Welche Agenten gibt es?
python agenten/agent.py --liste

# 1) Du spielst selbst das LLM – kostenlos, ohne Internet
python agenten/llm_spielen.py                                        # bequem in einem Fenster mit Team-Karte
python agenten/agent.py --agent datenbank-analyst --modell mensch    # oder im Terminal

# 2) Mit Claude (API-Key von console.anthropic.com)
$env:ANTHROPIC_API_KEY = "sk-ant-..."
python agenten/agent.py --agent datenbank-analyst --modell anthropic "Welche Klasse hat den besten Mathe-Schnitt?"

# 3) Mit einem lokalen Modell über Ollama (https://ollama.com)
ollama pull qwen2.5:7b
python agenten/agent.py --agent datenbank-analyst --modell ollama "Welche Klasse hat den besten Mathe-Schnitt?"

# Human-in-the-Loop: Noten eintragen nur mit Freigabe
python agenten/agent.py --agent notenverwalter --modell anthropic

# Multiagentensystem
python agenten/agent.py --agent koordinator --modell anthropic "Kurze Zwischenstand-Rückmeldung für die Klasse 10a in Informatik vor der nächsten Schulaufgabe"
```

Weitere Optionen:

| Option | Wirkung |
|---|---|
| `--modellname NAME` | anderes Modell, z. B. `claude-sonnet-5-5` oder `llama3.1:8b` |
| `--url URL` | anderer OpenAI-kompatibler Server (LM Studio, OpenAI, Schulserver …) |
| `--alles-erlauben` | keine Freigaben mehr (Autonomiestufe 3 – zum Ausprobieren) |
| `--leise` | `[HARNESS]`-Zeilen ausblenden |
| `--weg-zeigen` | am Ende den Weg des Laufs als Diagramm im Browser öffnen |

## Selbst das LLM spielen (`--modell mensch`)

### In einem Fenster mit Team-Karte (empfohlen)

```powershell
python agenten/llm_spielen.py
python agenten/llm_spielen.py --agent notenverwalter
python agenten/llm_spielen.py --agent koordinator "Zwischenstand Informatik 10a"
python agenten/llm_spielen.py --beispiel 0          # ohne das vorausgewählte Beispiel starten
```

Alles passiert in **einem Fenster**:

![LLM spielen: Team-Karte oben, darunter die Reiter](../docs/agenten/bilder/llm_spielen.png)

| Bereich | Was du dort siehst bzw. tust |
|---|---|
| **Team-Karte** (oben) | Alle Agenten aus `definitionen/`, links der Mensch, rechts der MCP-Server. Pfeile zeigen, was erlaubt ist: lila = Auftrag vom Menschen, orange = wer wen beauftragen darf, grün = wer in die Datenbank darf. Im Lauf leuchtet der Agent gelb, der gerade dran ist; ⏳ wartet, ✔ fertig. Eine laufende Delegation ist ein dicker oranger Pfeil (📨), das Ergebnis kommt als gestrichelter Bogen zurück (↩). Fragt ein Agent den Menschen (Rückfrage über `frage_mensch` oder Freigabe), läuft ein lila Bogen vom Agenten zum Menschen, die Antwort als Bogen zurück. Klick auf einen Agenten: vor dem Lauf geht der Auftrag an ihn, im Lauf springst du zu seinem Reiter. Klick auf **🪪** zeigt seine **Agent Card** wie bei A2A (siehe unten). |
| Reiter **👤 Mensch & Harness** | Auftrag eingeben, Rückfragen beantworten, Freigaben mit **✔ Erlauben / ✘ Ablehnen** erteilen, Ergebnis lesen. Graue Zeilen zeigen, was der Harness gerade tut (lässt sich ausschalten). |
| Reiter **🤖 *agent*** (einer pro Agent) | Genau das, was der Harness diesem Agenten zeigt, denn jeder Agent hat sein **eigenes LLM** mit eigenem Kontext: links der Verlauf (📨 Auftrag, 🔧 Tool-Ergebnisse, rechts deine Antworten), rechts **Das sieht das LLM** mit System-Prompt und Tools (ein Klick auf ein Tool fügt eine Vorlage ein). Unten gibst du deine Antwort als LLM ein. Darunter steht schon beim Tippen, wie der Harness sie verstehen wird. |
| Reiter **❓ Hilfe** | So spielst du das LLM, mit anklickbaren Beispielen. |

**Mehrere Agenten:** Startest du z. B. als `koordinator` und delegierst an den `datenbank-analyst`, bekommt er einen eigenen Reiter, und der wird angezeigt. Umschalten musst du nie, das macht der Harness. Gibt der Analyst seine Endantwort, springt die Anzeige zum Koordinator zurück, und die Antwort steht dort als Tool-Ergebnis. Jeder Agent hat eine **feste Farbe**: auf der Team-Karte, an seinem Reiter und bei seinen Zeilen und Kästen im Verlauf. So sieht man auch unten sofort, welcher Agent gerade spricht. Wird ein Agent ein zweites Mal beauftragt, wird sein Reiter geleert: neues Gedächtnis. So sieht man, dass der Harness für **jeden Agenten einen eigenen Kontext** baut.

**Rückfrage:** `frage_mensch` ist kein MCP-Tool, sondern ein Tool des **Harness**. Ruft das LLM eines Agenten es auf, hält der Harness dessen Schleife an, zeigt die Frage im Reiter des Menschen (mit Erklärkasten) und gibt die Antwort als Tool-Ergebnis an genau dieses LLM zurück.

**🪪 Agent Card:** In A2A stellt sich jeder Agent mit einer Visitenkarte (JSON, meist unter `/.well-known/agent-card.json`) vor: Name, Beschreibung, Adresse, Fähigkeiten (*skills*). Wir verwenden A2A nicht, aber [harness/agent_card.py](harness/agent_card.py) erzeugt aus der Definitionsdatei eine Karte im Format von A2A 1.0, damit man sie zeigen kann. Darunter steht, was **nicht** in der Karte steht (System-Prompt, Tools, Rechte): Das sieht ein fremder Agent nie.

Der **gelbe Rahmen** zeigt, wo gerade eine Eingabe erwartet wird. Bei einer Rückfrage oder Freigabe springt die Anzeige zum Reiter des Menschen.
Der Knopf **❓ Hilfe** öffnet den Hilfe-Reiter und erklärt ausführlich mit Beispielen, wie man als LLM handelt. Ein Klick auf ein Beispiel übernimmt es ins LLM-Feld.
**📘 Beispiel zum Durchklicken:** Beim Start ist im Reiter des Menschen unter **📘 Beispiel** schon *Team: Marie (10a) eine 2 in Informatik eintragen* ausgewählt (der Auftrag geht an den `koordinator`). In jedem Reiter steht dann die passende Eingabe (Auftrag, jede LLM-Antwort, die Antwort auf die Rückfrage), und ein blauer 📘-Hinweis erklärt, warum dieser Schritt so aussieht. Du drückst nur Enter, bei der Freigabe klickst du auf *✔ Erlauben*. Der Ablauf in 20 Schritten:

1. **koordinator** fragt nach, ob die 2 mündlich oder eine Schulaufgabe ist (Rückfrage an den Menschen).
2. **datenbank-analyst** findet Marie Hartmann (id 18), den Kurs Informatik 10a (id 2) und ihren Schnitt vorher: 2,35.
3. **notenverwalter** prüft die ids selbst nach und trägt die 2,0 ein, erst nach der Freigabe durch den Menschen.
4. **datenbank-analyst** wird noch einmal beauftragt (mit leerem Gedächtnis) und ermittelt den neuen Schnitt per AVG: 2,23. Der koordinator rechnet nicht selbst, jede Zahl kommt aus einer Abfrage.
5. **pruefer** sucht selbst über Name, Klasse und Fach und bestätigt beide Werte.
6. **koordinator** gibt das Ergebnis an den Menschen und nennt, wer was beigetragen hat.

Die Beispiele stehen in [beispiele.py](beispiele.py), weitere lassen sich dort ergänzen. Beim Beenden setzt `llm_spielen.py` die Noten in `schule.db` automatisch auf den Ausgangsstand zurück, damit die Zahlen beim nächsten Mal wieder stimmen (abschalten mit `--noten-behalten`).

Im Terminal läuft das gewohnte Protokoll mit. Es ist derselbe Harness wie bei `agent.py`, nur das Gehirn (`FensterLLM`) und der Mensch (`FensterMensch`) sind ausgetauscht.

### Im Terminal

Mit `--modell mensch` bist **du** das Sprachmodell. Der Harness zeigt dir in einem Kasten genau das, was ein echtes LLM bekommen würde: System-Prompt, verfügbare Tools und neue Nachrichten. Danach wartet er bei `LLM>` auf deine Antwort.

Du hast **zwei Möglichkeiten**, genau wie ein echtes LLM:

| Du tippst … | Bedeutung | Was der Harness macht |
|---|---|---|
| `tool NAME {json-argumente}` | **Tool-Aufruf:** "Harness, führe dieses Tool für mich aus." | ruft das Tool über MCP auf und zeigt dir das Ergebnis als neue Nachricht `[tool]` |
| normalen Text (ohne `tool` am Anfang) | **Endantwort:** "Ich bin fertig." | beendet den Agenten und gibt deinen Text als Ergebnis aus |

So ist ein Tool-Aufruf aufgebaut:

- zuerst das Wort `tool`,
- dann der Name des Tools, **ohne** Klammern,
- dann die Argumente als JSON. Hat das Tool keine Argumente (wie `list_tables`), lässt du sie weg.

### Beispiel: eine Notenübersicht

```powershell
python agenten/agent.py --agent datenbank-analyst --modell mensch "Notenübersicht: Durchschnitt pro Klasse und Fach"
```

Jede Zeile gibst du nach einem eigenen `LLM>` ein. Dazwischen führt der Harness das Tool aus und zeigt dir das Ergebnis.

```text
LLM> tool list_tables
LLM> tool describe_table {"table_name": "noten"}
LLM> tool describe_table {"table_name": "kurse"}
LLM> tool query_database {"query": "SELECT k.klasse, k.fach, ROUND(AVG(n.note),2) AS schnitt, COUNT(*) AS anzahl FROM noten n JOIN kurse k ON n.kurs_id = k.id GROUP BY k.klasse, k.fach ORDER BY k.klasse, k.fach"}
LLM> Notenübersicht: 10a Informatik Schnitt 2,05 (12 Noten), 10b Informatik 3,41 (8 Noten), ...  SQL: SELECT k.klasse, ...
```

Die letzte Zeile beginnt **nicht** mit `tool`. Sie ist deine Endantwort, und damit ist der Lauf beendet.

### Typische Stolpersteine

| Eingabe | Problem |
|---|---|
| `list_tables()` oder `{list_tables()}` | Ohne `tool` am Anfang ist das **Text**. Der Harness hält es für deine Endantwort und beendet den Agenten. |
| `tool list_tables()` | Keine Klammern hinter den Namen. Richtig: `tool list_tables` |
| `tool describe_table {'table_name': 'noten'}` | JSON braucht **doppelte** Anführungszeichen: `{"table_name": "noten"}` |
| `tool describe_table noten` | Argumente immer als JSON mit Namen. Die Namen stehen in der Tool-Liste in Klammern, z. B. `describe_table(table_name)`. |

Bei ungültigem JSON bricht der Lauf nicht ab: Der Harness zeigt ein Beispiel und du versuchst es noch einmal.

> 💡 **Darum geht es:** Der Harness *rät* nicht, was du gemeint hast. Er schaut nur auf die **Form** deiner Antwort: Beginnt sie mit `tool`, führt er etwas aus, sonst ist der Lauf zu Ende. Ein echtes LLM muss genau diese Unterscheidung treffen. Bei Claude oder Ollama heißt der Tool-Aufruf intern `tool_calls` (siehe [harness/llm.py](harness/llm.py)).

## So liest du die Ausgabe

```
[MENSCH ] Auftrag: Wie viele Schüler hat die 7a?
[AGENT  ] ▶ Agent 'datenbank-analyst' startet (Gehirn: anthropic/claude-haiku-5-5)
[HARNESS] Schritt 1/10: sende 1 Nachricht(en) + 3 Tool(s) an das LLM …
[LLM    ] möchte Tool 'query_database' mit {"query": "SELECT COUNT(*) FROM schueler WHERE klasse='7a'"}
[MCP    ] tools/call → query_database
[MCP    ] Ergebnis: [{"COUNT(*)": 17}]
[HARNESS] Schritt 2/10: sende 3 Nachricht(en) + 3 Tool(s) an das LLM …
[LLM    ] Die Klasse 7a hat 5 Schüler.
[AGENT  ] ■ Agent 'datenbank-analyst' ist fertig (2 Schritt(e)).
```

Jede Zeile sagt dir, **wer** gerade handelt. Unteragenten erscheinen eingerückt mit `│`.
Das vollständige Protokoll (inkl. System-Prompts und ungekürzter Ergebnisse) liegt in `agenten/protokolle/`.

## Den Weg als Bild ansehen

Nach jedem Lauf speichert der Harness zusätzlich den **Weg durch die Agenten-Schleife** als Diagramm:

- `agenten/protokolle/lauf_…_weg.html`: im Browser öffnen (oder gleich mit `--weg-zeigen` starten)
- `agenten/protokolle/lauf_…_weg.md`: dasselbe Diagramm als [Mermaid](https://mermaid.js.org)-Text, z. B. für GitHub oder [mermaid.live](https://mermaid.live)

```mermaid
flowchart TD
    k1(["👤 Auftrag:<br/>Trage Marie aus der 10a eine 2 in Informatik ein und berechne, wie sich ihr Notenschnitt …"]):::mensch
    k36(["✅ Ergebnis an den Menschen"]):::mensch
    subgraph a1["🤖 datenbank‑analyst"]
        k5(["📨 Auftrag von koordinator:<br/>Finde in der Schul-Datenbank die Schülerin Marie aus der Klasse 10a (id, Vor- und …"]):::agent
        k6["🧠 LLM von datenbank-analyst<br/>Schritt 1"]:::llm
        k7["🔧 query_database<br/>SELECT id, vorname, nachname, klasse FROM schueler WHERE vorname = 'Marie' AND klasse = …"]:::mcp
        k8["🧠 LLM von datenbank-analyst<br/>Schritt 2"]:::llm
        k9["🔧 query_database<br/>SELECT id, fach, klasse FROM kurse WHERE fach = 'Informatik' AND klasse = '10a'"]:::mcp
        k10["🧠 LLM von datenbank-analyst<br/>Schritt 3"]:::llm
        k11["🔧 query_database<br/>SELECT COUNT(*) AS anzahl, ROUND(AVG(note), 2) AS schnitt FROM noten WHERE schueler_id = …"]:::mcp
        k12["🧠 LLM von datenbank-analyst<br/>Schritt 4"]:::llm
        k13(["📤 Endantwort<br/>an koordinator"]):::agent
    end
    style a1 fill:#fffbeb,stroke:#ca8a04
    subgraph a2["🤖 notenverwalter"]
        k15(["📨 Auftrag von koordinator:<br/>Trage für Marie Hartmann (Klasse 10a, schueler_id 18) im Kurs Informatik der 10a (kurs_id …"]):::agent
        k16["🧠 LLM von notenverwalter<br/>Schritt 1"]:::llm
        k17["🔧 query_database<br/>SELECT s.id, s.vorname, s.nachname, s.klasse, k.id AS kurs_id, k.fach FROM schueler s …"]:::mcp
        k18["🧠 LLM von notenverwalter<br/>Schritt 2"]:::llm
        k19{"👤 Freigabe?<br/>add_grade"}:::mensch
        k20["🔧 add_grade<br/>18 2 2.0 mündlich"]:::mcp
        k21["🧠 LLM von notenverwalter<br/>Schritt 3"]:::llm
        k22(["📤 Endantwort<br/>an koordinator"]):::agent
    end
    style a2 fill:#fffbeb,stroke:#ca8a04
    subgraph a3["🤖 datenbank‑analyst"]
        k24(["📨 Auftrag von koordinator:<br/>Ermittle den aktuellen Notenschnitt der Schülerin Marie Hartmann (schueler_id 18) im Kurs …"]):::agent
        k25["🧠 LLM von datenbank-analyst<br/>Schritt 1"]:::llm
        k26["🔧 query_database<br/>SELECT COUNT(*) AS anzahl, ROUND(AVG(note), 2) AS schnitt FROM noten WHERE schueler_id = …"]:::mcp
        k27["🧠 LLM von datenbank-analyst<br/>Schritt 2"]:::llm
        k28(["📤 Endantwort<br/>an koordinator"]):::agent
    end
    style a3 fill:#fffbeb,stroke:#ca8a04
    subgraph a4["🤖 pruefer"]
        k30(["📨 Auftrag von koordinator:<br/>Prüfe mit eigenen Abfragen: Marie Hartmann (Klasse 10a) hatte in Informatik vorher 2 …"]):::agent
        k31["🧠 LLM von pruefer<br/>Schritt 1"]:::llm
        k32["🔧 query_database<br/>SELECT GROUP_CONCAT(n.note, ' / ') AS noten, COUNT(*) AS anzahl, ROUND(AVG(n.note), 2) AS …"]:::mcp
        k33["🧠 LLM von pruefer<br/>Schritt 2"]:::llm
        k34(["📤 Endantwort<br/>an koordinator"]):::agent
    end
    style a4 fill:#fffbeb,stroke:#ca8a04
    subgraph a0["🤖 koordinator"]
        k2["🧠 LLM von koordinator<br/>Schritt 1"]:::llm
        k3(["👤 Rückfrage:<br/>Soll die 2 als mündliche Note oder als Schulaufgabe eingetragen werden?"]):::mensch
        k4["🧠 LLM von koordinator<br/>Schritt 2"]:::llm
        k14["🧠 LLM von koordinator<br/>Schritt 3"]:::llm
        k23["🧠 LLM von koordinator<br/>Schritt 4"]:::llm
        k29["🧠 LLM von koordinator<br/>Schritt 5"]:::llm
        k35["🧠 LLM von koordinator<br/>Schritt 6"]:::llm
    end
    style a0 fill:#fffbeb,stroke:#ca8a04
    k1 --> k2
    k2 --> k3
    k3 --> k4
    k4 ==>|📨 delegiert| k5
    k5 --> k6
    k6 --> k7
    k7 --> k8
    k8 --> k9
    k9 --> k10
    k10 --> k11
    k11 --> k12
    k12 --> k13
    k13 -.->|↩ Ergebnis| k14
    k4 ~~~ k14
    k14 ==>|📨 delegiert| k15
    k15 --> k16
    k16 --> k17
    k17 --> k18
    k18 --> k19
    k19 -->|ja| k20
    k20 --> k21
    k21 --> k22
    k22 -.->|↩ Ergebnis| k23
    k14 ~~~ k23
    k23 ==>|📨 delegiert| k24
    k24 --> k25
    k25 --> k26
    k26 --> k27
    k27 --> k28
    k28 -.->|↩ Ergebnis| k29
    k23 ~~~ k29
    k29 ==>|📨 delegiert| k30
    k30 --> k31
    k31 --> k32
    k32 --> k33
    k33 --> k34
    k34 -.->|↩ Ergebnis| k35
    k29 ~~~ k35
    k35 --> k36
    linkStyle 3,14,24,31 stroke:#ea580c,stroke-width:3px
    linkStyle 12,22,29,36 stroke:#ea580c,stroke-width:3px,stroke-dasharray:8 5
    classDef llm fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef mcp fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef mensch fill:#fae8ff,stroke:#c026d3,color:#701a75
    classDef fehler fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    classDef agent fill:#fef9c3,stroke:#ca8a04,color:#713f12
```

Das Diagramm zeigt das Beispiel »Team: Marie (10a) eine 2 in Informatik eintragen« (siehe oben): Der koordinator fragt nach der Art der Note, der datenbank-analyst findet Marie und ihren Schnitt, der notenverwalter trägt die Note nach Freigabe ein, der datenbank-analyst ermittelt den neuen Schnitt, der pruefer bestätigt beides (2,35 → 2,23).

Die Farben entsprechen den Etiketten in der Konsole. Jeder Agent bekommt einen eigenen Kasten, und jeder hat sein **eigenes LLM** (🧠 *LLM von …*) mit eigenem Kontext. Der Auftraggeber steht links, seine Schritte laufen von oben nach unten. Wege zwischen den Agenten sind orange: dick für *📨 delegiert*, gestrichelt für *↩ Ergebnis* zurück zum Auftraggeber.
Rote Kästen zeigen, wo der Harness eingegriffen hat (blockiertes Tool, Schrittlimit).
Die HTML-Datei lädt nur das Zeichenprogramm mermaid.js aus dem Internet. Das Bild entsteht im Browser, die Daten des Laufs verlassen den Rechner nicht.

## Dateien

```
agenten/
├── agent.py               # Startprogramm (Kommandozeile)
├── llm_spielen.py         # du spielst das LLM – ein Fenster: Team-Karte + ein Reiter pro Agent (tkinter)
├── beispiele.py           # vorgefertigte Beispiele zum Durchklicken in llm_spielen.py
├── minimal_agent.py       # der kleinste mögliche Agent – zum Vergleichen
├── definitionen/          # S0: Hier wird festgelegt, was jeder Agent ist und darf
│   ├── datenbank-analyst.md
│   ├── notenverwalter.md
│   ├── pruefer.md
│   ├── berichtsautor.md
│   └── koordinator.md
└── harness/               # Der Harness – jede Datei hat genau eine Aufgabe
    ├── harness.py         # die Agenten-Schleife, Rechteprüfung, Delegation
    ├── llm.py             # Verbindung zum LLM (Anthropic, Ollama, Mensch)
    ├── mcp_bruecke.py     # MCP-Client: tools/list und tools/call
    ├── mensch.py          # alle Mensch-Maschine-Schnittstellen an einem Ort
    ├── definition.py      # liest die Definitionsdateien
    ├── protokoll.py       # farbige Ausgabe + JSONL-Protokoll
    └── weg.py             # Weg des Laufs als Mermaid-Diagramm
```

## Hinweise für Lehrkräfte

- **Ohne Budget:** Der Modus `--modell mensch` deckt alle Kernideen ab (Kontext, Schleife, Tools, Rechte, Freigabe, Delegation). Er eignet sich besonders als Einstieg, weil die Schülerinnen und Schüler das LLM *selbst spielen*.
- **Lokale Modelle:** Ollama mit `qwen2.5:7b` oder `llama3.1:8b` beherrscht Tool-Aufrufe und läuft auf Rechnern mit ca. 8 GB freiem Arbeitsspeicher. Einzelagenten funktionieren gut; das Multiagenten-Team ist für kleine Modelle oft zu anspruchsvoll – auch das ist ein guter Diskussionsanlass.
- **Kosten mit der API:** Ein Lauf des Einzelagenten kostet mit `claude-haiku-5-5` Bruchteile eines Cents bis wenige Cent; das Team ein Mehrfaches (siehe Token-Tabelle am Ende jedes Laufs). Ein Ausgabenlimit in der Anthropic-Konsole ist empfehlenswert.
- **Datenschutz:** Die Datenbank enthält ausschließlich erfundene Daten. Bei `--modell anthropic` werden Abfrageergebnisse an den Anbieter übertragen – mit echten Schülerdaten wäre das nicht zulässig. Guter Gesprächsanlass!
- **Kein A2A – mit Absicht:** Das Protokoll A2A (*Agent2Agent*) verbindet Agenten, die verschiedenen Besitzern gehören und als eigene Server laufen. Hier gehören alle Agenten demselben Besitzer und laufen in **einem** Harness. Delegation ist deshalb ein einfacher Funktionsaufruf, und der ganze Ablauf bleibt im Protokoll sichtbar. Ausführlich in [Kapitel 4](../docs/agenten/04_multiagenten.md#und-a2a-warum-wir-es-hier-nicht-verwenden).
- **Datenbank zurücksetzen:** `add_grade` verändert `schule.db`. `llm_spielen.py` setzt die Noten beim Beenden automatisch zurück (außer mit `--noten-behalten`). Sonst: `python create_database.py` stellt den Ausgangsstand wieder her.
