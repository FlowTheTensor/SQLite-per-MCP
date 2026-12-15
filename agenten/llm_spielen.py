#!/usr/bin/env python3
"""
LLM spielen – in einem Fenster mit Team-Karte statt im Terminal.

Dasselbe wie  python agenten/agent.py --modell mensch,  nur bequemer:
DU bist das Sprachmodell und antwortest im Reiter des Agenten.

    python agenten/llm_spielen.py
    python agenten/llm_spielen.py --agent notenverwalter
    python agenten/llm_spielen.py --agent koordinator "Zwischenstand Informatik 10a"
    python agenten/llm_spielen.py --beispiel 0      (ohne das vorausgewählte Beispiel starten)

Beispiele zum Durchklicken
--------------------------
    Im Reiter »Mensch« gibt es eine Auswahl »Beispiel«, beim Start ist das erste schon ausgewählt
    (das Team aus koordinator, datenbank-analyst, notenverwalter und pruefer trägt eine Note ein).
    Wählt man dort ein Beispiel (agenten/beispiele.py),
    steht in jedem Reiter schon die passende Eingabe: der Auftrag, jede LLM-Antwort, die Antwort auf
    die Rückfrage. Ein 📘-Hinweis erklärt, warum dieser Schritt so aussieht. Man drückt nur noch Enter
    (oder ändert die Eingabe vorher). Bei der Freigabe klickt man selbst auf Ja.

Ein Fenster für alles
---------------------
    OBEN   die TEAM-KARTE: alle Agenten (aus agenten/definitionen/), der Mensch und der MCP-Server,
           mit Pfeilen: Wer darf wen beauftragen (orange)? Wer darf in die Datenbank (grün)?
           Während des Laufs leuchtet auf, wer gerade dran ist, und Delegationen erscheinen
           als dicke Pfeile hin (📨) und gestrichelte Pfeile zurück (↩).
           Klick auf einen Agenten: vor dem Lauf »Auftrag an« diesen Agenten, im Lauf zu seinem Reiter.

    DARUNTER  Reiter
        👤 Mensch & Harness   Auftrag, Rückfragen, Freigaben (Ja/Nein-Knöpfe), Ergebnis.
                              Graue Zeilen zeigen, was der Harness gerade tut.
        🤖 <agent>            ein Reiter pro Agent: genau das, was der Harness diesem Agenten zeigt
                              (System-Prompt, Tools, Verlauf). Unten gibst DU als LLM die Antwort ein.
        ❓ Hilfe              So spielst du das LLM, mit anklickbaren Beispielen.

    Delegiert ein Agent (delegiere_an_X), bekommt X einen eigenen Reiter, und der wird angezeigt.
    Ist X fertig, springt die Anzeige zurück zum Auftraggeber.
    Wird X ein zweites Mal beauftragt, wird sein Reiter geleert: neues Gedächtnis!
    So sieht man: Jeder Agent hat sein EIGENES LLM mit eigenem Kontext – den baut der Harness für ihn.

Wer spricht mit wem?
--------------------

    ┌── Reiter Mensch ──────────┐   ┌── Reiter eines Agenten (DU als LLM) ──┐
    │ Auftrag, Rückfrage,       │   │ Kontext des Agenten, Tool-Wünsche,     │
    │ Freigabe, Ergebnis        │   │ Endantwort                             │
    └───────────┬───────────────┘   └──────────────┬─────────────────────────┘
                │   beide über Warteschlangen      │      (tkinter, Haupt-Thread)
                ▼                                  ▼
    ┌──────────── Harness (eigener Thread) ─────────────────┐
    │  derselbe Harness wie in agent.py:                    │
    │  Agenten-Schleife, Rechteprüfung, Delegation          │
    └──────────────┬────────────────────────────────────────┘
                   │ stdio / JSON-RPC (MCP)
                   ▼
            src/index.py (MCP-Server)  ──SQL──►  schule.db

Am Harness wird NICHTS geändert. Wir tauschen nur zwei Bausteine aus:
    - das "Gehirn":  FensterLLM statt MenschLLM   (fragt im Fenster statt mit input())
    - den Menschen:  FensterMensch statt Mensch   (Freigabe und Rückfrage im Fenster)
Das zeigt nebenbei: Dem Harness ist es egal, WER das LLM ist und WIE der Mensch eingreift.

Warum zwei Threads?
    Fenster müssen ständig auf Klicks reagieren (Haupt-Thread, tkinter).
    Der Harness muss gleichzeitig auf deine Antwort WARTEN können (eigener Thread).
    Die beiden reden nur über zwei Warteschlangen (queue.Queue) miteinander:
        _auftraege  Harness -> Fenster   "Zeig diese Nachricht an", "Agent X ist dran"
        _antworten  Fenster -> Harness   "Das hat der Mensch / das LLM eingegeben"

Aufbau der Datei:
    1. Hilfetext          – was im Reiter »❓ Hilfe« steht
    2. FensterLLM         – das "Gehirn": schickt den Kontext ans Agenten-Fenster und wartet auf dich
    3. FensterMensch      – Mensch-Maschine-Schnittstellen S2, S3, S5 im Hauptfenster
    4. FensterProtokoll   – Harness-Meldungen zusätzlich als graue Zeilen im Hauptfenster
    5. Verlauf            – ein Chat mit Sprechblasen (benutzen Mensch- und Agenten-Reiter)
    6. AgentFenster       – ein Reiter pro Agent: Kontext + LLM-Eingabe (Name von früher)
    6b. TeamKarte         – oben im Fenster: alle Agenten mit Pfeilen, live hervorgehoben
    7. HauptFenster       – das eine Fenster: Team-Karte, Reiter, startet den Lauf
    8. Start

Benötigt keine weiteren Pakete: tkinter gehört zu Python.
"""

import argparse
import asyncio
import json
import queue
import re
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))

from beispiele import BEISPIELE
from harness import Harness, MCPBruecke, Mensch, Protokoll, alle_definitionen, lade_definition
from harness.agent_card import agent_card, nicht_in_der_karte
from harness.llm import als_llm_antwort, zerlege_llm_eingabe


# ============================================================================
# 1. Hilfetext
# ============================================================================
# Aufbau: Liste von (Art, Text).  Art ist "h1", "h2", "text", "code" oder "hinweis".
# Zeilen der Art "code" kann man im Hilfe-Reiter anklicken: Dann landen sie im LLM-Eingabefeld
# des Agenten, der gerade dran ist.
HILFE = [
    ("h1", "So spielst du das LLM"),
    ("text", "Du bist jetzt das Sprachmodell (LLM) eines Agenten. Jeder Agent hat sein EIGENES LLM und "
             "einen eigenen Reiter. Darin siehst du genau das, was ein echtes LLM sehen würde:\n"
             "  • rechts »Das sieht das LLM«: den System-Prompt und deine Tools\n"
             "  • im Chat: den Auftrag und die Ergebnisse deiner Tool-Aufrufe\n\n"
             "Oben zeigt die Team-Karte alle Agenten und wer wen beauftragen darf. Im Reiter »👤 Mensch & Harness« sitzt der Mensch: Er gibt den Auftrag, beantwortet "
             "Rückfragen und erteilt Freigaben. Dort siehst du auch, was der Harness gerade tut.\n\n"
             "Wichtig: Als LLM kannst du NICHTS selbst ausführen. Du kannst nur aufschreiben, was du gern "
             "hättest. Ausführen tut das der Harness, und vorher prüft er, ob du das darfst."),

    ("h2", "Deine zwei Möglichkeiten"),
    ("text", "1) TOOL-AUFRUF: »Harness, führe dieses Tool für mich aus.«\n"
             "   Die Eingabe beginnt mit dem Wort  tool .\n"
             "   Danach bekommst du das Ergebnis links im Chat (🔧) und bist wieder dran.\n\n"
             "2) ENDANTWORT: »Ich bin fertig.«\n"
             "   Jeder Text, der NICHT mit  tool  beginnt.\n"
             "   Damit endet der Agent. Deine Antwort geht an den, der ihn beauftragt hat:\n"
             "   an den Menschen oder an einen anderen Agenten."),
    ("hinweis", "Der Harness rät nicht, was du meinst. Er schaut nur auf die FORM: Beginnt deine "
                "Eingabe mit »tool«, ist es ein Tool-Aufruf, sonst eine Endantwort. "
                "Unter dem Eingabefeld siehst du schon beim Tippen, wie der Harness deine Eingabe verstehen wird."),

    ("h2", "Aufbau eines Tool-Aufrufs"),
    ("code", 'tool NAME {"argument": "wert"}'),
    ("text", "  • zuerst das Wort  tool\n"
             "  • dann der Name des Tools, OHNE Klammern\n"
             "  • dann die Argumente als JSON-Objekt in { }. Hat das Tool keine Argumente, lässt du sie weg.\n"
             "  • Die Namen der Argumente stehen bei den Tools in Klammern, z. B. describe_table(table_name).\n"
             "  • JSON braucht doppelte Anführungszeichen \" \". Zahlen schreibt man ohne Anführungszeichen."),
    ("hinweis", "Bequemer: Klick rechts auf einen Tool-Knopf. Dann steht die passende Vorlage schon im "
                "Eingabefeld, und du musst nur noch die Werte eintragen."),

    ("h2", "Beispiele: die Datenbank erkunden"),
    ("text", "Welche Tabellen gibt es? (kein Argument)"),
    ("code", "tool list_tables"),
    ("text", "Welche Spalten hat die Tabelle noten?"),
    ("code", 'tool describe_table {"table_name": "noten"}'),
    ("text", "Eine Abfrage stellen: Wie viele Schüler hat die 7a?"),
    ("code", "tool query_database {\"query\": \"SELECT COUNT(*) AS anzahl FROM schueler WHERE klasse = '7a'\"}"),
    ("text", "Texte INNERHALB der SQL-Abfrage schreibst du mit einfachen Anführungszeichen ' ', "
             "damit sie sich nicht mit den doppelten von JSON beißen."),

    ("h2", "Beispiel: eine ganze Notenübersicht, Schritt für Schritt"),
    ("text", "Auftrag des Menschen: »Notenübersicht: Durchschnitt pro Klasse und Fach«\n\n"
             "Schritt 1 – Tabellen ansehen:"),
    ("code", "tool list_tables"),
    ("text", "   ← links kommt: schueler, lehrer, kurse, noten\n\n"
             "Schritt 2 – Spalten der wichtigen Tabellen ansehen:"),
    ("code", 'tool describe_table {"table_name": "noten"}'),
    ("code", 'tool describe_table {"table_name": "kurse"}'),
    ("text", "   ← noten hat kurs_id und note, kurse hat id, fach und klasse\n\n"
             "Schritt 3 – die eigentliche Abfrage:"),
    ("code", 'tool query_database {"query": "SELECT k.klasse, k.fach, ROUND(AVG(n.note),2) AS schnitt, '
             'COUNT(*) AS anzahl FROM noten n JOIN kurse k ON n.kurs_id = k.id GROUP BY k.klasse, k.fach '
             'ORDER BY k.klasse, k.fach"}'),
    ("text", "   ← links kommt eine Liste, z. B. 10a | Informatik | 2.05 | 12\n\n"
             "Schritt 4 – Endantwort (OHNE »tool«), mit Zahlen nur aus dem Ergebnis:"),
    ("code", "Notenübersicht: 10a Informatik Schnitt 2,05 (12 Noten), 10b Informatik 3,41 (8 Noten), … "
             "SQL: SELECT k.klasse, k.fach, ROUND(AVG(n.note),2) … GROUP BY k.klasse, k.fach"),

    ("h2", "Beispiel zum Durchklicken: das Team trägt eine Note ein"),
    ("text", "Beim Start ist im Reiter »Mensch« unter »📘 Beispiel« schon »" + BEISPIELE[0].titel + "« ausgewählt. "
             "Dann steht in jedem Reiter die passende Eingabe, und ein 📘-Hinweis erklärt den Schritt. "
             "Du drückst nur Enter, bei der Freigabe klickst du auf »✔ Erlauben«.\n"
             "Alle LLM-Schritte (anklicken fügt sie ins Feld des Agenten ein, der gerade dran ist):"),
    *[eintrag for wer, agent, eingabe, _erkl in BEISPIELE[0].schritte if wer == "llm"
      for eintrag in (("text", f"als {agent}:"), ("code", eingabe.replace("\n", " ")))],

    ("h2", "Beispiele für besondere Tools"),
    ("text", "Diese Tools hat nicht jeder Agent. Schau rechts im Reiter des Agenten nach, ob du sie hast."),
    ("text", "Den Menschen zurückfragen (wenn der Auftrag unklar ist) – z. B. koordinator, notenverwalter:"),
    ("code", 'tool frage_mensch {"frage": "Für welche Klasse und welches Fach soll die Übersicht sein?"}'),
    ("text", "   ← Der Reiter »Mensch« wird angezeigt, und der Mensch antwortet dort im Feld »Mensch«. "
             "Seine Antwort kommt als Tool-Ergebnis zu dir.\n\n"
             "Eine Note eintragen – nur notenverwalter, und nur mit Freigabe durch einen Menschen:"),
    ("code", 'tool add_grade {"schueler_id": 18, "kurs_id": 2, "note": 2.0, "art": "mündlich"}'),
    ("text", "   ← Vorher die ids mit query_database herausfinden! Der Harness fragt den Menschen, ob er "
             "das erlaubt. Sagt er Nein, bekommst du die Ablehnung als Ergebnis.\n\n"
             "Eine Teilaufgabe an einen anderen Agenten abgeben – nur koordinator:"),
    ("code", 'tool delegiere_an_datenbank-analyst {"auftrag": "Berechne den Notendurchschnitt der Klasse 10a '
             'in Informatik und gib die verwendete SQL-Abfrage mit an."}'),

    ("h2", "Mehrere Agenten: ein Reiter pro Agent"),
    ("text", "Startest du als koordinator, spielst du nacheinander MEHRERE Agenten. Umschalten musst du "
             "dabei nie – das macht der Harness:\n\n"
             "  1. Im Reiter »koordinator« schreibst du  tool delegiere_an_datenbank-analyst {\"auftrag\": \"…\"}\n"
             "  2. 🔀 Der Harness startet den datenbank-analyst. Sein EIGENER Reiter erscheint, und auf der "
             "Team-Karte leuchtet der Pfeil 📨 auf.\n     Ab jetzt bist du der datenbank-analyst. Er kennt nur den Auftrag (📨), nicht den Verlauf "
             "des Koordinators.\n     Der Reiter des Koordinators wartet so lange (⏳).\n"
             "  3. Als datenbank-analyst arbeitest du ganz normal mit Tools und gibst am Ende eine ENDANTWORT.\n"
             "  4. 🔙 Der Reiter »koordinator« wird wieder angezeigt (auf der Karte: ↩ Ergebnis). Die Endantwort des Analysten steht dort\n"
             "     als Tool-Ergebnis (🔧 »Antwort von datenbank-analyst«). Der Analysten-Reiter bleibt zum "
             "Nachlesen offen (✔ fertig).\n"
             "  5. Als koordinator delegierst du weiter (z. B. an pruefer) oder gibst die Endantwort an den Menschen.\n\n"
             "Wird ein Agent ein zweites Mal beauftragt, wird sein Reiter geleert: Er hat ein neues, leeres "
             "Gedächtnis.\nJeder Agent hat eine eigene Farbe: auf der Team-Karte oben, an seinem Reiter und bei seinen "
             "Meldungen im Verlauf."),
    ("hinweis", "Genau so arbeitet der Harness mit einem echten LLM: Für jeden Agenten baut er einen eigenen "
                "Kontext (System-Prompt, Tools, Verlauf) – das sind hier die getrennten Reiter. Das LLM selbst "
                "»weiß« nicht, dass es gerade die Rolle gewechselt hat; es bekommt einfach einen anderen Kontext."),

    ("h2", "Was passiert nach deinem Tool-Wunsch?"),
    ("text", "Der Harness prüft in dieser Reihenfolge (siehe harness/harness.py, _fuehre_aus):\n"
             "  1. frage_mensch?           → Rückfrage an den Menschen\n"
             "  2. delegiere_an_…?         → anderer Agent startet (eigener Reiter)\n"
             "  3. Tool in deiner Liste?   → wird über MCP ausgeführt\n"
             "  4. Tool mit Freigabe?      → erst den Menschen fragen, dann ausführen\n"
             "  5. alles andere            → BLOCKIERT: »Du hast keine Berechtigung …«\n\n"
             "Probier ruhig ein Tool aus, das nicht in deiner Liste steht. Du wirst sehen: Der Harness "
             "lässt sich nicht überreden."),

    ("h2", "Typische Stolpersteine"),
    ("text", "  list_tables()            → ohne »tool« ist das eine ENDANTWORT, der Agent ist sofort fertig\n"
             "  tool list_tables()       → keine Klammern hinter den Namen\n"
             "  tool describe_table noten        → Argumente immer als JSON mit Namen\n"
             "  {'table_name': 'noten'}  → JSON braucht doppelte Anführungszeichen\n"
             "  Zahlen erfinden          → jede Zahl in der Endantwort muss aus einem Tool-Ergebnis stammen"),

    ("h2", "Bedienung"),
    ("text", "  Gelber Rahmen     zeigt, wo gerade eine Eingabe erwartet wird\n"
             "  Enter             senden\n"
             "  Umschalt + Enter  neue Zeile (für längere Endantworten)\n"
             "  Tool-Knöpfe       Vorlage ins LLM-Feld einfügen\n"
             "  Klick auf ein Beispiel hier in der Hilfe  → landet im LLM-Feld des Agenten, der dran ist\n"
             "  Team-Karte        Klick auf einen Agenten: vor dem Lauf Auftrag an ihn, im Lauf sein Reiter\n"
             "  ⏹ Abbrechen       stoppt den Lauf – wie Strg+C im Terminal, Schnittstelle S4\n"
             "  ⏻ Beenden         schließt das ganze Programm – auch mitten im Lauf – und setzt die Noten\n"
             "                    in schule.db auf den Ausgangsstand zurück (eingetragene Noten sind dann weg)\n"
             "  Im Terminal läuft das ausführliche Protokoll des Harness mit."),
]


# ============================================================================
# Hilfsmittel für die zwei Threads
# ============================================================================
class LaufAbgebrochen(Exception):
    """Der Mensch hat auf ⏹ Abbrechen geklickt (Schnittstelle S4)."""


ABBRUCH = object()  # besonderer Wert in der Warteschlange _antworten: "bitte abbrechen"


# ============================================================================
# 2. FensterLLM – DU bist das Gehirn
# ============================================================================
class FensterLLM:
    """Gleiche Schnittstelle wie AnthropicLLM, OpenAIKompatibelLLM und MenschLLM (harness/llm.py):

        antworte(system, nachrichten, tools)  ->  {"text", "tool_calls", "verbrauch"}

    Wer ruft es auf?  Der Harness in jedem Schritt der Agenten-Schleife
    (harness.py: starte_agent -> self.llm.antworte). Das läuft im Harness-Thread.
    """

    def __init__(self, haupt: "HauptFenster"):
        self.name = "mensch im Chat-Fenster (du bist das LLM)"
        self.haupt = haupt
        self._gesehen = {}    # pro Agent: wie viele Nachrichten schon in seinem Fenster stehen
        self._letzter = None  # welcher Agent zuletzt dran war (wichtig bei Delegation)
        self._aufrufe = {}    # pro Agent: wievielter LLM-Aufruf das ist
        self._kette = []      # wer hat wen beauftragt, z. B. ["koordinator", "datenbank-analyst"]

    def antworte(self, system: str, nachrichten: list, tools: list) -> dict:
        h = self.haupt
        # Welcher Agent ist das? Der Harness schreibt es in den System-Prompt (harness.py: _system_prompt).
        treffer = re.search(r"Du bist der Agent '([^']+)'", system)
        agent = treffer.group(1) if treffer else "agent"

        # --- a) Wer bin ich gerade? ---
        # Du musst den Agenten NIE selbst wechseln. Das macht der Harness:
        #   delegiere_an_X  -> der Harness startet X, und du spielst ab jetzt X
        #   X antwortet mit Text (Endantwort) -> der Harness kehrt zum Auftraggeber zurück
        # Die Kette merkt sich, wer wen beauftragt hat. Delegation läuft verschachtelt
        # (erst wenn X fertig ist, geht es beim Auftraggeber weiter), darum reicht ein Stapel.
        if agent in self._kette:
            while self._kette[-1] != agent:
                self._kette.pop()           # Unteragenten sind fertig -> zurück nach oben
        else:
            self._kette.append(agent)       # neuer (Unter-)Agent

        if agent not in self._gesehen:
            art = "start" if self._letzter is None else "hin"
            self._gesehen[agent] = 0
            self._aufrufe[agent] = 0
        elif len(nachrichten) < self._gesehen[agent]:
            art = "neu"                     # Verlauf kürzer als vorhin -> Agent wurde neu gestartet
            self._gesehen[agent] = 0
        elif agent != self._letzter:
            art = "zurueck"                 # ein Unteragent ist fertig, der Auftraggeber macht weiter
        else:
            art = "weiter"                  # derselbe Agent ist wieder dran
        vorher = self._letzter
        self._letzter = agent
        self._aufrufe[agent] += 1

        # --- b) Nur die NEUEN Nachrichten an das Agenten-Fenster schicken ---
        neue = nachrichten[self._gesehen[agent]:]
        self._gesehen[agent] = len(nachrichten) + 1  # +1: deine Antwort gleich
        h.im_fenster(h.agent_ist_dran, agent, art, vorher, list(self._kette),
                     system, tools, self._aufrufe[agent], list(neue))

        # --- c) Auf deine Eingabe im Agenten-Fenster warten ---
        eingabe = h.warte_auf("llm", agent=agent)
        return als_llm_antwort(zerlege_llm_eingabe(eingabe))


# ============================================================================
# 3. FensterMensch – die Mensch-Maschine-Schnittstellen im Hauptfenster
# ============================================================================
class FensterMensch(Mensch):
    """Wie Mensch (harness/mensch.py), nur fragt es im Fenster statt mit input().

    S1 Auftrag   -> Feld »Mensch« im Hauptfenster (HauptFenster._mensch_senden)
    S2 Freigabe  -> Knöpfe Erlauben/Ablehnen       (freigabe)
    S3 Rückfrage -> Feld »Mensch«                  (rueckfrage)
    S4 Abbruch   -> Knopf ⏹ Abbrechen
    S5 Ergebnis  -> Ergebnis-Blase im Reiter Mensch (ergebnis_zeigen)

    Wer ruft es auf?  Der Harness (harness.py: _fuehre_aus), im Harness-Thread.
    """

    def __init__(self, protokoll, haupt: "HauptFenster", alles_erlauben: bool = False):
        super().__init__(protokoll, alles_erlauben)
        self.haupt = haupt

    # S2 ---------------------------------------------------------------
    def freigabe(self, agent: str, tool: str, argumente: dict, tiefe: int = 0) -> tuple[bool, str]:
        beschreibung = f"Agent '{agent}' möchte '{tool}' aufrufen mit {json.dumps(argumente, ensure_ascii=False)}"
        if self.alles_erlauben:
            self.protokoll.schreibe("HARNESS", f"Automatisch erlaubt (--alles-erlauben): {beschreibung}", tiefe)
            return True, ""
        self.protokoll.schreibe("HARNESS", f"⚠ FREIGABE NÖTIG: {beschreibung}", tiefe)

        h = self.haupt
        h.im_fenster(h.freigabe_dialog, agent, beschreibung)  # Dialog öffnet sich im Fenster-Thread …
        erlaubt, grund = h.warte_auf("freigabe")             # … und wir warten hier auf das Ergebnis
        if erlaubt:
            self.protokoll.schreibe("MENSCH", "Freigabe erteilt ✔", tiefe)
        else:
            self.protokoll.schreibe("MENSCH", f"Freigabe verweigert ✘ {grund}", tiefe)
        return erlaubt, grund

    # S3 ---------------------------------------------------------------
    def rueckfrage(self, agent: str, frage: str, tiefe: int = 0) -> str:
        self.protokoll.schreibe("AGENT", f"❓ {agent} fragt dich: {frage}", tiefe)
        antwort = self.haupt.warte_auf("mensch", hinweis=f"❓ {agent} fragt dich: {frage}", agent=agent)
        self.protokoll.schreibe("MENSCH", f"Antwort: {antwort}", tiefe)
        return antwort or "(keine Antwort)"

    # S5 ---------------------------------------------------------------
    def ergebnis_zeigen(self, text: str):
        h = self.haupt
        h.im_fenster(h.verlauf.blase, "links", "📋 Ergebnis für den Menschen (S5)", text, "ergebnis")
        h.im_fenster(h.ergebnis_auf_karte)


# ============================================================================
# 4. FensterProtokoll – Harness-Meldungen auch im Hauptfenster
# ============================================================================
class FensterProtokoll(Protokoll):
    """Schreibt wie gewohnt ins Terminal und in die JSONL-Datei (harness/protokoll.py)
    und zeigt die Meldungen zusätzlich als graue Zeilen im Hauptfenster.
    MENSCH-Meldungen nicht: Die stehen dort schon als Blasen."""

    def __init__(self, haupt: "HauptFenster"):
        super().__init__(ausfuehrlich=True)
        self.haupt = haupt
        self.agent_auf_tiefe = {}   # tiefe -> Name des Agenten, der auf dieser Ebene läuft

    def schreibe(self, wer, text, tiefe=0, daten=None, nur_datei=False):
        super().schreibe(wer, text, tiefe, daten, nur_datei)
        if nur_datei or wer == "MENSCH":
            return
        treffer = re.match(r"▶ Agent '([^']+)' startet", str(text))
        if treffer:
            self.agent_auf_tiefe[tiefe] = treffer.group(1)
        if wer == "HARNESS" and not self.haupt.harness_zeilen_zeigen:
            return
        self.haupt.im_fenster(self.haupt.verlauf.notiz, wer, str(text), tiefe, self.agent_auf_tiefe.get(tiefe))


# ============================================================================
# 5. Verlauf – ein Chat mit Sprechblasen
# ============================================================================
FARBEN = {
    "hintergrund": "#f4f4f6",
    "chat": "#ffffff",
    "mensch": "#f3e5f5",       # Mensch (lila, wie [MENSCH] im Terminal)
    "mensch_rand": "#8e24aa",
    "tool": "#e8f5e9",         # Tool-Ergebnisse vom Harness (grün, wie [MCP] im Terminal)
    "tool_rand": "#2e7d32",
    "auftrag": "#fff8e1",      # Auftrag an einen Agenten (gelb, wie [AGENT])
    "auftrag_rand": "#f9a825",
    "ergebnis": "#eceff1",
    "ergebnis_rand": "#37474f",
    "llm": "#e3f2fd",          # DU als LLM (blau, wie [LLM] im Terminal)
    "llm_rand": "#1565c0",
    "wechsel": "#fff3e0",      # Hinweis auf Wechsel zwischen Agenten (orange)
    "wechsel_rand": "#ef6c00",
    "aktiv": "#ffd54f",        # Rahmen um das Feld, in dem gerade eine Eingabe erwartet wird
    "inaktiv": "#d0d0d0",
    "ok": "#2e7d32",
    "warnung": "#e65100",
    "fehler": "#c62828",
    "grau": "#757575",
}
# Jeder Agent hat eine FESTE Farbe: auf der Team-Karte, an seinem Reiter und im Verlauf.
# Bewusst kein Lila (Mensch), Grün (MCP), Orange (Delegation), Gelb (dran) und Blau (LLM).
AGENTEN_FARBEN = ["#00838f", "#c2185b", "#3949ab", "#6d4c41", "#827717", "#455a64"]


def agent_farbe(name: str | None) -> str | None:
    """Feste Farbe eines Agenten (Reihenfolge wie im Ordner definitionen/). None, wenn kein Agent."""
    namen = alle_definitionen()
    if name not in namen:
        return None
    return AGENTEN_FARBEN[namen.index(name) % len(AGENTEN_FARBEN)]


def hell(farbe: str, anteil: float = 0.88) -> str:
    """Helle Variante einer Farbe (für Hintergründe): mit Weiß gemischt."""
    r, g, b = (int(farbe[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(round(c + (255 - c) * anteil) for c in (r, g, b))

SCHRIFT = ("Segoe UI", 10)
SCHRIFT_FETT = ("Segoe UI", 10, "bold")
SCHRIFT_KLEIN = ("Segoe UI", 9)
MONO = ("Consolas", 10)
BEISPIEL_FARBE = "#0d47a1"   # 📘-Hinweise der vorgefertigten Beispiele


class Verlauf:
    """Ein Text-Feld, in das Sprechblasen (kleine Frames) eingebettet werden.

        blase(seite, ...)  links oder rechts eine Sprechblase
        notiz(wer, text)   kleine graue Zeile in der Mitte (Harness-Meldungen)
        kasten(titel, ...) auffälliger Hinweis in der Mitte (z. B. Agentenwechsel)
    """

    def __init__(self, eltern):
        self.rahmen = tk.Frame(eltern, bg=FARBEN["chat"])
        self.text = tk.Text(self.rahmen, bg=FARBEN["chat"], relief="flat", wrap="word",
                            state="disabled", cursor="arrow", padx=8, pady=8)
        rollbalken = tk.Scrollbar(self.rahmen, command=self.text.yview)
        self.text.configure(yscrollcommand=rollbalken.set)
        rollbalken.pack(side="right", fill="y")
        self.text.pack(fill="both", expand=True)
        for seite in ("links", "rechts", "mitte"):
            self.text.tag_configure(seite, justify={"links": "left", "rechts": "right", "mitte": "center"}[seite])
        self.text.bind("<Configure>", self._umbruch_anpassen)
        self.blasen: list[tk.Label] = []   # Texte, die sich an die Breite anpassen (62 %)
        self.notizen: list[tk.Label] = []  # graue Zeilen (fast volle Breite)

    def blase(self, seite: str, titel: str, text: str, art: str, mono: bool = False, farbe: str | None = None):
        """Eine Sprechblase links oder rechts. art bestimmt die Farbe (siehe FARBEN),
        farbe (optional) ist die Farbe eines Agenten: dann Rahmen und Titel in seiner Farbe."""
        rand = farbe or FARBEN[f"{art}_rand"]
        grund = hell(farbe, 0.9) if farbe else FARBEN[art]
        rahmen = tk.Frame(self.text, bg=grund, highlightthickness=2,
                          highlightbackground=rand, padx=10, pady=6)
        tk.Label(rahmen, text=titel, font=SCHRIFT_FETT, fg=rand, bg=grund,
                 anchor="w").pack(anchor="w")
        inhalt = tk.Label(rahmen, text=text, font=MONO if mono else SCHRIFT, bg=grund,
                          justify="left", anchor="w", wraplength=self._blasen_breite())
        inhalt.pack(anchor="w")
        self.blasen.append(inhalt)
        for w in (rahmen, inhalt):
            w.bind("<Double-Button-1>", lambda e, t=text: self._kopieren(t))  # Doppelklick kopiert
        self._einfuegen(rahmen, seite, (rahmen, inhalt))

    def notiz(self, wer: str, text: str, tiefe: int = 0, agent: str | None = None):
        """Eine kleine Zeile in der Mitte: Was macht der Harness gerade?
        agent: für welchen Agenten die Zeile ist – davor steht sein Name in seiner Farbe."""
        farbe = {"FEHLER": FARBEN["fehler"], "AGENT": "#b07d00", "MCP": FARBEN["tool_rand"],
                 "LLM": FARBEN["llm_rand"]}.get(wer, FARBEN["grau"])
        einzeilig = " ".join(text.split())  # mehrzeilige Ergebnisse (JSON) zu einer Zeile zusammenziehen
        if len(einzeilig) > 160:
            einzeilig = einzeilig[:160] + " …"
        zeile = tk.Frame(self.text, bg=FARBEN["chat"])
        teile = [zeile]
        a_farbe = agent_farbe(agent)
        if a_farbe:
            marke = tk.Label(zeile, text=f"{'│ ' * tiefe}▌{agent}", font=("Segoe UI", 9, "bold"), fg=a_farbe,
                             bg=FARBEN["chat"])
            marke.pack(side="left", anchor="n")
            teile.append(marke)
            vorne = ""
        else:
            vorne = "│ " * tiefe
        label = tk.Label(zeile, text=f"{vorne}[{wer}] {einzeilig}", font=SCHRIFT_KLEIN, fg=farbe,
                         bg=FARBEN["chat"], wraplength=self._notiz_breite(), justify="left")
        label.pack(side="left")
        teile.append(label)
        self.notizen.append(label)
        self._einfuegen(zeile, "links", tuple(teile), abstand=False)  # links: Einrückung zeigt die Ebene

    def kasten(self, titel: str, text: str, art: str = "wechsel", farbe: str | None = None):
        """Ein auffälliger Kasten in der Mitte. farbe (optional): Farbe des Agenten, um den es geht."""
        rand = farbe or FARBEN[f"{art}_rand"]
        grund = hell(farbe) if farbe else FARBEN[art]
        rahmen = tk.Frame(self.text, bg=grund, highlightthickness=3,
                          highlightbackground=rand, padx=14, pady=8)
        tk.Label(rahmen, text=titel, font=("Segoe UI", 11, "bold"), fg=rand,
                 bg=grund).pack()
        inhalt = tk.Label(rahmen, text=text, font=SCHRIFT, bg=grund, justify="center",
                          wraplength=self._blasen_breite())
        inhalt.pack()
        self.blasen.append(inhalt)
        self._einfuegen(rahmen, "mitte", (rahmen, inhalt))

    def leeren(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self.blasen.clear()
        self.notizen.clear()

    # --- intern ---
    def _einfuegen(self, widget, seite: str, mausrad_widgets: tuple, abstand: bool = True):
        # Mausrad über der Blase soll den Chat rollen (sonst "schluckt" die Blase das Ereignis)
        for w in mausrad_widgets:
            w.bind("<MouseWheel>", lambda e: self.text.yview_scroll(int(-e.delta / 120), "units"))
        self.text.configure(state="normal")
        self.text.insert("end", "\n", seite)
        self.text.window_create("end", window=widget, padx=4, pady=4 if abstand else 0)
        self.text.tag_add(seite, "end-2c linestart", "end-1c")
        if abstand:
            self.text.insert("end", "\n", seite)
        self.text.configure(state="disabled")
        self._ans_ende_rollen()

    def _ans_ende_rollen(self):
        # Kurz warten, bis tkinter die neue Blase ausgemessen hat – sonst rollt es nicht ganz nach unten.
        def rollen():
            self.text.yview_moveto(1.0)
            self.text.xview_moveto(0)  # immer am linken Rand bleiben
        self.text.after(30, rollen)

    def _blasen_breite(self) -> int:
        return max(280, int(self.text.winfo_width() * 0.62))

    def _notiz_breite(self) -> int:
        return max(280, self.text.winfo_width() - 60)

    def _umbruch_anpassen(self, _ereignis=None):
        """Fenster wurde größer/kleiner -> Zeilenumbruch anpassen. Ohne Umbruch wäre eine lange
        Zeile breiter als der Chat, und er würde seitlich verrutschen."""
        for inhalt in self.blasen:
            inhalt.configure(wraplength=self._blasen_breite())
        for notiz in self.notizen:
            notiz.configure(wraplength=self._notiz_breite())

    def _kopieren(self, text: str):
        self.text.clipboard_clear()
        self.text.clipboard_append(text)


def tool_vorlage(tool: dict) -> str:
    """Baut aus dem Eingabe-Schema eines Tools eine Vorlage, z. B.
        tool describe_table {"table_name": ""}
    Texte werden "", Zahlen 0 – so sieht man gleich, was man ausfüllen muss."""
    eigenschaften = tool["input_schema"].get("properties", {})
    if not eigenschaften:
        return f"tool {tool['name']}"
    platzhalter = {"integer": 0, "number": 0.0, "boolean": False}
    werte = {name: platzhalter.get(info.get("type"), "") for name, info in eigenschaften.items()}
    return f"tool {tool['name']} {json.dumps(werte, ensure_ascii=False)}"


# ============================================================================
# 6. AgentFenster – ein Reiter pro Agent (das, was sein LLM sieht)
# ============================================================================
class AgentFenster:
    """Zeigt den Kontext EINES Agenten und nimmt deine Antwort als sein LLM entgegen.

    Wer ruft was auf?
        HauptFenster.agent_ist_dran  -> kontext_zeigen, nachrichten_zeigen, dran
        du (Enter / Senden)          -> _senden  -> Warteschlange -> Harness
    """

    def __init__(self, haupt: "HauptFenster", name: str, nummer: int):
        self.haupt = haupt
        self.name = name
        self.farbe = agent_farbe(name) or AGENTEN_FARBEN[nummer % len(AGENTEN_FARBEN)]
        self.tools: list[dict] = []
        self.tool_namen: set[str] = set()
        self.erster_auftrag_gezeigt = False

        # Kein eigenes Fenster mehr, sondern ein REITER im Hauptfenster
        self.fenster = tk.Frame(haupt.reiter, bg=self.farbe)
        haupt.reiter.add(self.fenster, text=f"🤖 {name}")

        innen = tk.Frame(self.fenster, bg=FARBEN["hintergrund"])
        innen.pack(fill="both", expand=True, padx=4, pady=4)  # farbiger Rand = Farbe des Agenten
        # Reihenfolge ist wichtig: Wird das Fenster zu klein, schneidet tkinter zuerst ab, was
        # ZULETZT eingepackt wurde. Darum kommt die Eingabe (unten) VOR dem Chat (Mitte):
        # So bleibt das Eingabefeld immer sichtbar, und nur der Chat wird kleiner.
        self._kopf_bauen(innen)
        self._eingabe_bauen(innen)
        self._mitte_bauen(innen)

    # --- Aufbau ---
    def _kopf_bauen(self, eltern):
        kopf = tk.Frame(eltern, bg=FARBEN["hintergrund"], padx=10, pady=6)
        kopf.pack(fill="x")
        tk.Label(kopf, text=f"🤖 {self.name}", font=("Segoe UI", 14, "bold"), fg=self.farbe,
                 bg=FARBEN["hintergrund"]).pack(side="left")
        tk.Label(kopf, text="  🧠 eigenes LLM, eigener Kontext – das bist DU", font=SCHRIFT,
                 fg=FARBEN["llm_rand"], bg=FARBEN["hintergrund"]).pack(side="left")
        self.status = tk.Label(kopf, text="", font=SCHRIFT_FETT, bg=FARBEN["hintergrund"])
        self.status.pack(side="right", padx=10)

    def _mitte_bauen(self, eltern):
        mitte = tk.PanedWindow(eltern, orient="horizontal", sashwidth=6, bg=FARBEN["hintergrund"])
        mitte.pack(fill="both", expand=True, padx=8)

        links = tk.Frame(mitte, bg=FARBEN["chat"])
        spalten = tk.Frame(links, bg=FARBEN["chat"])
        spalten.pack(fill="x")
        tk.Label(spalten, text="📨 Auftrag  ·  🔧 Ergebnisse vom Harness", font=SCHRIFT_FETT,
                 fg=FARBEN["tool_rand"], bg=FARBEN["chat"]).pack(side="left", padx=10, pady=4)
        tk.Label(spalten, text=f"🤖 Du als {self.name}", font=SCHRIFT_FETT,
                 fg=FARBEN["llm_rand"], bg=FARBEN["chat"]).pack(side="right", padx=10, pady=4)
        self.verlauf = Verlauf(links)
        self.verlauf.rahmen.pack(fill="both", expand=True)
        mitte.add(links, stretch="always", minsize=420)

        seite = tk.Frame(mitte, bg=FARBEN["llm"], padx=10, pady=8)
        tk.Label(seite, text="🧠 Das sieht das LLM", font=("Segoe UI", 12, "bold"),
                 fg=FARBEN["llm_rand"], bg=FARBEN["llm"]).pack(anchor="w")
        self.kontext_titel = tk.Label(seite, text="", font=SCHRIFT, bg=FARBEN["llm"], justify="left", anchor="w")
        self.kontext_titel.pack(anchor="w", fill="x", pady=(2, 6))
        # Tools unten verankern und VOR dem System-Prompt einpacken: Bei wenig Platz wird der
        # System-Prompt kleiner (er hat einen Rollbalken), die Tool-Knöpfe bleiben sichtbar.
        self.tool_liste = tk.Frame(seite, bg=FARBEN["llm"])
        self.tool_liste.pack(side="bottom", fill="x", pady=(2, 0))
        tk.Label(seite, text="Deine Tools – Klick fügt eine Vorlage ein:", font=SCHRIFT_FETT,
                 bg=FARBEN["llm"]).pack(side="bottom", anchor="w")
        tk.Label(seite, text="System-Prompt (vom Harness gebaut):", font=SCHRIFT_FETT,
                 bg=FARBEN["llm"]).pack(anchor="w")
        system_rahmen = tk.Frame(seite, bg=FARBEN["llm"])
        system_rahmen.pack(fill="both", expand=True, pady=(2, 8))
        self.system_text = tk.Text(system_rahmen, height=4, wrap="word", font=SCHRIFT_KLEIN, relief="flat",
                                   state="disabled", bg="#f8fbff")
        system_rollbalken = tk.Scrollbar(system_rahmen, command=self.system_text.yview)
        self.system_text.configure(yscrollcommand=system_rollbalken.set)
        system_rollbalken.pack(side="right", fill="y")
        self.system_text.pack(fill="both", expand=True)
        mitte.add(seite, minsize=280, width=350)

    def _eingabe_bauen(self, eltern):
        self.llm_rahmen = tk.Frame(eltern, bg=FARBEN["llm"], highlightthickness=3,
                                   highlightbackground=FARBEN["inaktiv"], padx=8, pady=6)
        self.llm_rahmen.pack(side="bottom", fill="x", padx=8, pady=8)
        tk.Label(self.llm_rahmen, text=f"🤖 DEINE ANTWORT ALS LLM VON  {self.name}", font=("Segoe UI", 11, "bold"),
                 fg=FARBEN["llm_rand"], bg=FARBEN["llm"]).pack(anchor="w")
        tk.Label(self.llm_rahmen, text='tool NAME {"argument": "wert"}  →  Tool-Aufruf\n'
                                       "anderer Text  →  Endantwort (der Agent ist fertig)",
                 font=SCHRIFT_KLEIN, fg=FARBEN["grau"], bg=FARBEN["llm"], justify="left").pack(anchor="w")
        # 📘 Hinweis zum vorgefertigten Beispiel (nur sichtbar, wenn ein Beispiel läuft)
        self.beispiel_label = tk.Label(self.llm_rahmen, text="", font=SCHRIFT_FETT, fg=BEISPIEL_FARBE,
                                       bg=FARBEN["llm"], justify="left", anchor="w", wraplength=900)
        self.eingabe = tk.Text(self.llm_rahmen, height=4, wrap="word", font=MONO)
        self.eingabe.pack(fill="x", pady=4)
        self.eingabe.bind("<Return>", lambda e: self._senden() or "break")
        self.eingabe.bind("<KP_Enter>", lambda e: self._senden() or "break")
        # Umschalt+Enter: eigene Bindung, die nichts tut. Ohne sie würde <Return> oben auch hier greifen
        # und senden. So fügt tkinter ganz normal eine neue Zeile ein.
        self.eingabe.bind("<Shift-Return>", lambda e: None)
        self.eingabe.bind("<KeyRelease>", lambda e: self._erkennung_zeigen())

        zeile = tk.Frame(self.llm_rahmen, bg=FARBEN["llm"])
        zeile.pack(fill="x")
        self.erkennung = tk.Label(zeile, text="", font=SCHRIFT_FETT, bg=FARBEN["llm"], anchor="w",
                                  justify="left", wraplength=700)
        self.erkennung.pack(side="left", fill="x", expand=True)
        self.knopf = tk.Button(zeile, text="Senden ⏎", command=self._senden, state="disabled")
        self.knopf.pack(side="right")

    # --- Anzeige (aufgerufen vom HauptFenster) ---
    def kontext_zeigen(self, system: str, tools: list, aufruf: int, kette: list):
        self.kontext_titel.configure(text=f"LLM-Aufruf Nr. {aufruf} für {self.name}")
        self.system_text.configure(state="normal")
        self.system_text.delete("1.0", "end")
        self.system_text.insert("1.0", system)
        self.system_text.configure(state="disabled")

        if [t["name"] for t in tools] == [t["name"] for t in self.tools]:
            return  # gleiche Tools wie vorher -> Knöpfe nicht neu bauen
        self.tools = tools
        self.tool_namen = {t["name"] for t in tools}
        for kind in self.tool_liste.winfo_children():
            kind.destroy()
        if not tools:
            tk.Label(self.tool_liste, text="(keine Tools – du kannst nur antworten)", bg=FARBEN["llm"],
                     font=SCHRIFT_KLEIN).pack(anchor="w")
        for t in tools:
            parameter = ", ".join(t["input_schema"].get("properties", {}).keys())
            tk.Button(self.tool_liste, text=f"{t['name']}({parameter})", font=MONO, anchor="w",
                      relief="groove", bg="white",
                      command=lambda t=t: self.vorlage_einfuegen(tool_vorlage(t))).pack(fill="x", pady=(4, 0))
            beschreibung = (t["description"] or "").strip().splitlines()
            tk.Label(self.tool_liste, text=beschreibung[0] if beschreibung else "", font=SCHRIFT_KLEIN,
                     fg=FARBEN["grau"], bg=FARBEN["llm"], wraplength=320, justify="left",
                     anchor="w").pack(fill="x")

    def nachrichten_zeigen(self, nachrichten: list, kette: list, erster_auftrag_vom_menschen: bool):
        """Die neuen Nachrichten aus dem Verlauf, den der Harness diesem Agenten schickt."""
        for n in nachrichten:
            if n["role"] == "user":
                von = kette[-2] if len(kette) > 1 else "dem Menschen"
                if erster_auftrag_vom_menschen:
                    von = "dem Menschen"
                self.verlauf.blase("links", f"📨 Auftrag von {von} an {self.name}", n["content"], "auftrag",
                                   farbe=agent_farbe(von))
            elif n["role"] == "tool":
                text = n["content"]
                if len(text) > 3000:
                    text = text[:3000] + "\n… (gekürzt – das vollständige Ergebnis steht im Protokoll)"
                name = n["name"]
                farbe = None
                if name.startswith("delegiere_an_"):
                    titel = f"🔧 Harness: Antwort von {name.removeprefix('delegiere_an_')} (Ergebnis von {name})"
                    farbe = agent_farbe(name.removeprefix("delegiere_an_"))
                elif name == "frage_mensch":
                    titel = "🔧 Harness: Antwort des Menschen (Ergebnis von frage_mensch)"
                else:
                    titel = f"🔧 Harness: Ergebnis von {name}"
                self.verlauf.blase("links", titel, text, "tool", mono=True, farbe=farbe)
            # role "assistant" = deine eigenen Antworten -> stehen schon rechts im Chat

    def dran(self):
        """Du bist als dieser Agent dran: Reiter anzeigen, gelber Rahmen, Cursor ins Feld."""
        self.haupt.reiter.select(self.fenster)
        self.llm_rahmen.configure(highlightbackground=FARBEN["aktiv"], highlightcolor=FARBEN["aktiv"])
        self.knopf.configure(state="normal")
        self.status.configure(text="🟡 Du bist dran", fg="#b07d00")
        self.eingabe.focus_set()
        self._erkennung_zeigen()

    def beispiel_zeigen(self, text: str):
        """📘-Hinweis über dem Eingabefeld zeigen (leerer Text = ausblenden)."""
        self.beispiel_label.configure(text=text)
        if text:
            self.beispiel_label.pack(anchor="w", fill="x", before=self.eingabe, pady=(2, 0))
        else:
            self.beispiel_label.pack_forget()

    def warten(self, text: str):
        """Dieser Agent wartet (auf den Harness, einen Unteragenten oder den Menschen)."""
        self.llm_rahmen.configure(highlightbackground=FARBEN["inaktiv"], highlightcolor=FARBEN["inaktiv"])
        self.knopf.configure(state="disabled")
        self.status.configure(text=text, fg=FARBEN["grau"])
        self.beispiel_zeigen("")

    def neu_starten(self):
        """Der Agent wurde noch einmal beauftragt: neues, leeres Gedächtnis."""
        self.verlauf.leeren()
        self.verlauf.kasten("🔄 NEUES GEDÄCHTNIS",
                            f"{self.name} wurde noch einmal beauftragt. Der Harness startet ihn mit leerem "
                            f"Verlauf – er erinnert sich an nichts von vorhin!")

    # --- deine Eingabe ---
    def vorlage_einfuegen(self, vorlage: str):
        """Schreibt eine Vorlage ins LLM-Feld und setzt den Cursor in das erste leere "" (falls vorhanden)."""
        self.eingabe.delete("1.0", "end")
        self.eingabe.insert("1.0", vorlage)
        stelle = vorlage.find('""')
        if stelle >= 0:
            self.eingabe.mark_set("insert", f"1.0 + {stelle + 1} chars")
        self.eingabe.focus_set()
        self._erkennung_zeigen()

    def _senden(self):
        if not self.haupt.wartet_auf_llm(self.name):
            self.status.configure(text="Du bist gerade nicht dran.", fg=FARBEN["warnung"])
            return
        text = self.eingabe.get("1.0", "end").strip()
        if not text:
            return
        zerlegt = zerlege_llm_eingabe(text)
        if zerlegt["art"] == "fehler":
            messagebox.showwarning("Ungültige Eingabe", f"{zerlegt['meldung']}\n\nBeispiel:\n"
                                   'tool describe_table {"table_name": "noten"}', parent=self.fenster)
            return
        if zerlegt["art"] == "text" and self._sieht_aus_wie_tool(text):
            if not messagebox.askyesno(
                    "Wirklich Endantwort?",
                    "Deine Eingabe sieht aus wie ein Tool-Aufruf, beginnt aber nicht mit »tool«.\n\n"
                    "Der Harness behandelt sie deshalb als ENDANTWORT, und der Agent ist sofort fertig.\n\n"
                    "Trotzdem so senden?", parent=self.fenster):
                return

        self.eingabe.delete("1.0", "end")
        self._erkennung_zeigen()
        if zerlegt["art"] == "tool":
            anzeige = f"tool {zerlegt['name']}"
            if zerlegt["argumente"]:
                anzeige += " " + json.dumps(zerlegt["argumente"], ensure_ascii=False)
            self.verlauf.blase("rechts", f"🤖 Du als {self.name}: Tool-Wunsch an den Harness", anzeige, "llm",
                               mono=True, farbe=self.farbe)
            self.warten("⚙ Der Harness bearbeitet deinen Tool-Wunsch …")
            if zerlegt["name"] == "frage_mensch":
                self.verlauf.kasten("❓ Rückfrage an den Menschen",
                                    "frage_mensch ist ein Tool des HARNESS, nicht des MCP-Servers.\n"
                                    "Der Harness hält deine Schleife an und fragt den Menschen (Reiter »Mensch«).\n"
                                    "Seine Antwort kommt gleich hier als Tool-Ergebnis zurück.")
        else:
            self.verlauf.blase("rechts", f"🤖 Du als {self.name}: Endantwort", text, "llm", farbe=self.farbe)
            self.warten("✔ fertig – Endantwort abgegeben")
        self.haupt.llm_hat_geantwortet(text)

    def _sieht_aus_wie_tool(self, text: str) -> bool:
        """Beginnt der Text mit einem Tool-Namen, z. B. "list_tables()" oder "{list_tables()}"?"""
        erstes_wort = re.split(r"[\s({]", text.lstrip("{[( "), maxsplit=1)[0]
        return erstes_wort in self.tool_namen

    def _erkennung_zeigen(self):
        """Zeigt schon beim Tippen, wie der Harness die Eingabe verstehen wird."""
        text = self.eingabe.get("1.0", "end").strip()
        if not text:
            self.erkennung.configure(text="", fg=FARBEN["grau"])
            return
        zerlegt = zerlege_llm_eingabe(text)
        if zerlegt["art"] == "fehler":
            self.erkennung.configure(text=f"✘ {zerlegt['meldung']}", fg=FARBEN["fehler"])
        elif zerlegt["art"] == "tool" and zerlegt["name"] not in self.tool_namen:
            self.erkennung.configure(
                text=f"⚠ TOOL-AUFRUF: »{zerlegt['name']}« steht nicht in deiner Liste – der Harness wird es blockieren.",
                fg=FARBEN["warnung"])
        elif zerlegt["art"] == "tool":
            self.erkennung.configure(text=f"✔ Wird erkannt als TOOL-AUFRUF: {zerlegt['name']}", fg=FARBEN["ok"])
        elif self._sieht_aus_wie_tool(text):
            self.erkennung.configure(
                text="⚠ Sieht aus wie ein Tool-Aufruf, beginnt aber nicht mit »tool« → wäre eine ENDANTWORT!",
                fg=FARBEN["warnung"])
        else:
            self.erkennung.configure(text="✔ Wird erkannt als ENDANTWORT – danach ist der Agent fertig.",
                                     fg=FARBEN["llm_rand"])

    def schliessen(self):
        self.haupt.reiter.forget(self.fenster)
        self.fenster.destroy()


# ============================================================================
# 6b. TeamKarte – alle Agenten auf einen Blick, mit Pfeilen
# ============================================================================
class TeamKarte:
    """Zeichnet oben im Fenster das ganze Team (tk.Canvas), von links nach rechts:

        👤 Mensch  ──Auftrag──►  Agenten, die niemand beauftragt  ──📨──►  ihre Spezialisten  ──►  🔧 MCP-Server

    Woher kommt das Bild?  Nur aus den Definitionsdateien (agenten/definitionen/*.md):
        delegiert_an        -> orange Pfeile zwischen Agenten
        tools               -> grüner Pfeil zum MCP-Server (lesen)
        tools_mit_freigabe  -> zusätzlich »✍ mit Freigabe« (z. B. add_grade)
    Ändert man eine Definition, ändert sich beim nächsten Start auch die Karte.

    Während des Laufs zeigt die Karte den ZUSTAND jedes Agenten (gelb = dran, ⏳ = wartet,
    ✔ = fertig) und die gerade laufenden Delegationen als dicke Pfeile.
    """

    BREITE_KASTEN, HOEHE_KASTEN = 200, 42
    ZUSTAND = {   # Füllfarbe, Rahmenfarbe, Zeichen
        "": ("#ffffff", "#9e9e9e", ""),
        "dran": ("#fff3c4", "#f9a825", "🟡 dran"),
        "wartet": ("#f5f5f5", "#9e9e9e", "⏳ wartet"),
        "fertig": ("#e8f5e9", "#2e7d32", "✔ fertig"),
    }

    def __init__(self, eltern, beim_klick, karte_zeigen):
        self.beim_klick = beim_klick
        self.karte_zeigen = karte_zeigen   # Klick auf 🪪: Agent Card dieses Agenten anzeigen
        self.canvas = tk.Canvas(eltern, height=265, bg="#fbfbfd", highlightthickness=0)
        self.canvas.bind("<Configure>", lambda e: self.zeichnen())
        self.definitionen = {}
        for name in alle_definitionen():
            try:
                self.definitionen[name] = lade_definition(name)
            except Exception:
                pass
        self.start = None           # an wen der Mensch den Auftrag gibt
        self.zustand = {}           # agent -> "", "dran", "wartet", "fertig"
        self.hin = set()            # laufende Delegationen (von, nach)
        self.zurueck = set()        # gerade zurückgemeldete Ergebnisse (von, nach)
        self.ergebnis_an_mensch = False
        self.lauf_aktiv = False
        self.frage = None           # (agent, text): Agent wartet auf den Menschen (Rückfrage, Freigabe)
        self.antwort = None         # (agent, text): Antwort des Menschen geht gerade zurück

    # --- Zustand ändern (vom HauptFenster aufgerufen) ---
    def zuruecksetzen(self, start: str):
        self.start, self.zustand, self.hin, self.zurueck = start, {}, set(), set()
        self.ergebnis_an_mensch = False
        self.frage = self.antwort = None
        self.zeichnen()

    def mensch_gefragt(self, agent: str, text: str):
        """Der Harness hält die Schleife von agent an und fragt den Menschen (S2 Freigabe, S3 Rückfrage)."""
        self.frage, self.antwort = (agent, text), None
        self.zeichnen()

    def mensch_antwortet(self, agent: str, text: str):
        self.frage, self.antwort = None, (agent, text)
        self.zeichnen()

    def setze(self, agent: str, zustand: str):
        self.zustand[agent] = zustand
        self.zeichnen()

    def delegation(self, von: str, nach: str):
        self.zurueck.clear()
        self.antwort = None
        self.hin.add((von, nach))
        self.zeichnen()

    def rueckkehr(self, von: str, nach: str):
        """von (Unteragent) ist fertig, sein Ergebnis geht an nach (Auftraggeber)."""
        self.hin.discard((nach, von))
        self.zurueck = {(von, nach)}
        self.antwort = None
        self.zeichnen()

    # --- Aufbau: welcher Agent steht in welcher Spalte? ---
    def _spalten(self) -> list[list[str]]:
        namen = list(self.definitionen)
        beauftragt = {z for d in self.definitionen.values() for z in d.delegiert_an}
        tiefe = {n: 0 for n in namen if n not in beauftragt}
        # Breitensuche: Spezialisten stehen eine Spalte rechts von ihrem Auftraggeber
        offen = list(tiefe)
        while offen:
            n = offen.pop(0)
            for z in self.definitionen[n].delegiert_an:
                if z in self.definitionen and tiefe.get(z, -1) < tiefe[n] + 1 and tiefe[n] < len(namen):
                    tiefe[z] = tiefe[n] + 1
                    offen.append(z)
        spalten = [[] for _ in range(max(tiefe.values(), default=0) + 1)]
        for n in namen:
            spalten[tiefe.get(n, 0)].append(n)
        # Agenten ohne Auftraggeber, die selbst niemanden beauftragen, stehen neben den Spezialisten
        if len(spalten) > 1:
            for n in [n for n in spalten[0] if not self.definitionen[n].delegiert_an]:
                spalten[0].remove(n)
                spalten[1].append(n)
        return [sp for sp in spalten if sp]

    # --- Zeichnen ---
    def zeichnen(self):
        c = self.canvas
        c.delete("all")
        breite = max(c.winfo_width(), 900)
        hoehe = max(c.winfo_height(), 200) - 18       # unten Platz für die Legende
        spalten = self._spalten()
        n_spalten = len(spalten) + 2                      # + Mensch links, MCP-Server rechts
        abstand = breite / n_spalten
        pos = {}                                          # name -> (x_mitte, y_mitte)
        pos["👤 Mensch"] = (abstand * 0.5, hoehe / 2)
        for i, sp in enumerate(spalten):
            for j, name in enumerate(sp):
                pos[name] = (abstand * (i + 1.5), hoehe * (j + 1) / (len(sp) + 1))
        pos["🔧 MCP"] = (abstand * (n_spalten - 0.5), hoehe / 2)
        bk, hk = self.BREITE_KASTEN / 2, self.HOEHE_KASTEN / 2

        def pfeil(von, nach, farbe, dicke=1.5, strich=None, text="", versatz=0):
            (x1, y1), (x2, y2) = pos[von], pos[nach]
            x1 += bk if von not in ("👤 Mensch",) else 55
            x2 -= bk if nach not in ("🔧 MCP",) else 65
            y1, y2 = y1 + versatz, y2 + versatz
            c.create_line(x1, y1, x2, y2, arrow="last", fill=farbe, width=dicke, dash=strich,
                          arrowshape=(10 + dicke * 2, 12 + dicke * 2, 4 + dicke))
            if text:  # Beschriftung im ersten Drittel des Pfeils, etwas darüber
                c.create_text(x1 + (x2 - x1) * 0.35, y1 + (y2 - y1) * 0.35 - 11, text=text, fill=farbe,
                              font=SCHRIFT_FETT)

        def zurueck_pfeil(von, nach, farbe, text):
            """Gestrichelter Pfeil von rechts (Unteragent) nach links (Auftraggeber)."""
            (x1, y1), (x2, y2) = pos[von], pos[nach]
            x1 -= bk
            x2 += bk if nach != "👤 Mensch" else 55
            # als Bogen UNTER dem Hinweg, damit man Hin- und Rückweg auseinanderhalten kann
            tief = max(y1, y2) + 38
            c.create_line(x1, y1 + 6, (x1 + x2) / 2, tief, x2, y2 + 6, smooth=True, arrow="last", fill=farbe,
                          width=3, dash=(7, 4), arrowshape=(16, 18, 7))
            c.create_text((x1 + x2) / 2, tief - 2, text=text, fill=farbe, font=SCHRIFT_FETT,
                          anchor="n")

        # 1) Pfeile aus den Definitionen (dünn) – was ist ERLAUBT?
        for name, d in self.definitionen.items():
            for ziel in d.delegiert_an:
                if ziel in pos:
                    pfeil(name, ziel, "#f0b27a")
            if d.tools or d.tools_mit_freigabe:
                pfeil(name, "🔧 MCP", "#a5d6a7")
        for name in spalten[0]:
            pfeil("👤 Mensch", name, "#e1bee7")

        # 2) Was passiert GERADE? (dick)
        if self.start in pos:
            pfeil("👤 Mensch", self.start, FARBEN["mensch_rand"], 3, text="Auftrag")
        for von, nach in self.hin:
            if von in pos and nach in pos:
                pfeil(von, nach, "#ea580c", 3.5, text="📨 delegiert")
        for von, nach in self.zurueck:
            if von in pos and nach in pos:
                zurueck_pfeil(von, nach, "#ea580c", "↩ Ergebnis")
        if self.ergebnis_an_mensch and self.start in pos:
            zurueck_pfeil(self.start, "👤 Mensch", FARBEN["mensch_rand"], "✅ Ergebnis")

        def mensch_bogen(agent, text, zum_menschen):
            """Bogen OBERHALB zwischen Agent und Mensch: Rückfrage/Freigabe hin, Antwort zurück."""
            (xa, ya), (xm, ym) = pos[agent], pos["👤 Mensch"]
            hoch = min(ya, ym) - 62
            punkte = [xa - bk * 0.4, ya - hk, (xa + xm) / 2, hoch, xm, ym - 30]
            if not zum_menschen:
                punkte = punkte[4:] + punkte[2:4] + punkte[:2]
            c.create_line(*punkte, smooth=True, arrow="last", fill=FARBEN["mensch_rand"], width=3,
                          dash=(4, 3) if zum_menschen else None, arrowshape=(16, 18, 7))
            c.create_text((xa + xm) / 2, hoch + 8, text=text, fill=FARBEN["mensch_rand"], font=SCHRIFT_FETT,
                          anchor="s")

        if self.frage and self.frage[0] in pos:
            mensch_bogen(self.frage[0], self.frage[1], True)
        if self.antwort and self.antwort[0] in pos:
            mensch_bogen(self.antwort[0], self.antwort[1], False)

        # 3) Kästen
        x, y = pos["👤 Mensch"]
        c.create_oval(x - 55, y - 30, x + 55, y + 30, fill=FARBEN["mensch"], outline=FARBEN["mensch_rand"], width=2)
        c.create_text(x, y, text="👤 Mensch\n(du)", font=SCHRIFT_FETT, fill=FARBEN["mensch_rand"], justify="center")
        x, y = pos["🔧 MCP"]
        c.create_rectangle(x - 65, y - 34, x + 65, y + 34, fill=FARBEN["tool"], outline=FARBEN["tool_rand"], width=2)
        c.create_text(x, y, text="🔧 MCP-Server\nsrc/index.py\n🗄 schule.db", font=SCHRIFT_FETT,
                      fill=FARBEN["tool_rand"], justify="center")

        for name, d in self.definitionen.items():
            x, y = pos[name]
            fuellung, rand, zeichen = self.ZUSTAND[self.zustand.get(name, "")]
            eigen = agent_farbe(name) or rand           # feste Farbe des Agenten
            dicke = 4 if self.zustand.get(name) == "dran" else 2.5
            marke = f"kasten_{name}"
            if self.zustand.get(name) == "dran":           # gelber Schein außen: »gerade dran«
                c.create_rectangle(x - bk - 5, y - hk - 5, x + bk + 5, y + hk + 5, outline=rand, width=3,
                                   tags=(marke,))
            c.create_rectangle(x - bk, y - hk, x + bk, y + hk, fill=fuellung, outline=eigen, width=dicke,
                               tags=(marke,))
            c.create_rectangle(x - bk, y - hk, x - bk + 7, y + hk, fill=eigen, outline=eigen, tags=(marke,))
            zeile2 = "🧠 eigenes LLM"
            if d.tools_mit_freigabe:
                zeile2 += "  ✍ mit Freigabe"
            elif not d.tools and not d.delegiert_an:
                zeile2 += "  · keine Tools"
            c.create_text(x - 6, y - 9, text=f"🤖 {name}", font=SCHRIFT_FETT, fill=eigen, tags=(marke,))
            c.create_text(x, y + 10, text=zeichen or zeile2, font=SCHRIFT_KLEIN,
                          fill=rand if zeichen else FARBEN["grau"], tags=(marke,))
            c.tag_bind(marke, "<Button-1>", lambda e, n=name: self.beim_klick(n))
            c.tag_bind(marke, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(marke, "<Leave>", lambda e: c.configure(cursor=""))
            # 🪪 Agent Card (wie bei A2A): kleines Kartensymbol oben rechts im Kasten
            karte = f"card_{name}"
            c.create_rectangle(x + bk - 26, y - hk + 3, x + bk - 3, y - hk + 21, fill="#e3f2fd",
                               outline="#90caf9", tags=(karte,))
            c.create_text(x + bk - 14, y - hk + 12, text="🪪", font=SCHRIFT_KLEIN, tags=(karte,))
            c.tag_bind(karte, "<Button-1>", lambda e, n=name: self.karte_zeigen(n))
            c.tag_bind(karte, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(karte, "<Leave>", lambda e: c.configure(cursor=""))

        # Legende
        c.create_text(8, hoehe + 14, anchor="sw", font=SCHRIFT_KLEIN, fill=FARBEN["grau"],
                      text="Farbe = Agent (auch in Reitern und Verlauf) · 🪪 Agent Card (A2A) · lila: Mensch · "
                           "orange: darf beauftragen (dick = läuft, gestrichelt = Ergebnis zurück) · grün: darf in die DB · "
                           "Klick auf Agent: sein Reiter")


# ============================================================================
# 7. HauptFenster – das eine Fenster: Team-Karte, Reiter für Mensch und Agenten
# ============================================================================
OHNE_BEISPIEL = "– kein Beispiel (eigener Auftrag) –"


class HauptFenster:
    def __init__(self, root: tk.Tk, agent: str, auftrag: str | None, alles_erlauben: bool,
                 beispiel: int | None = None):
        self.root = root
        self.start_auftrag = auftrag
        self.beispiel = None       # gewähltes Beispiel aus beispiele.py (oder None = eigener Auftrag)
        self.beispiel_nr = 0       # welcher Schritt des Beispiels als Nächstes kommt

        # --- Verbindung zwischen den Threads (siehe Dateikopf) ---
        self._auftraege = queue.Queue()  # Harness -> Fenster
        self._antworten = queue.Queue()  # Fenster -> Harness
        self._warte_auf = None           # worauf wartet der Harness? ("llm", agent) | ("mensch", agent) | None
        self.lauf_aktiv = False
        self.harness_zeilen_zeigen = True  # normale Variable, damit der Harness-Thread sie lesen darf

        self.agenten: dict[str, AgentFenster] = {}  # ein Reiter pro Agent
        self.aktiver_agent: str | None = None
        self.weg_datei = None
        self.hilfe_fenster = None

        root.title("LLM spielen – Mensch, Harness und Agenten-Team")
        breite = min(1400, int(root.winfo_screenwidth() * 0.92))
        hoehe = min(940, int(root.winfo_screenheight() * 0.9))
        root.geometry(f"{breite}x{hoehe}+10+10")
        root.minsize(980, 700)
        root.configure(bg=FARBEN["hintergrund"])

        # Aufbau von oben nach unten: Knopfleiste, Team-Karte, Reiter. Die Statuszeile kommt
        # VOR den Reitern in die Packliste (unten verankert), damit sie immer sichtbar bleibt.
        self._oben_bauen(alles_erlauben)
        self.status = tk.Label(root, text="", anchor="w", font=SCHRIFT_KLEIN, fg=FARBEN["grau"],
                               bg=FARBEN["hintergrund"], padx=10)
        self.status.pack(side="bottom", fill="x", pady=(0, 4))
        self.karte = TeamKarte(root, self._karte_klick, self.agent_card_zeigen)
        self.card_reiter = None
        self.karte.canvas.pack(fill="x", padx=10, pady=(0, 4))
        self.reiter = ttk.Notebook(root)
        self.reiter.pack(fill="both", expand=True, padx=10)
        self.mensch_reiter = tk.Frame(self.reiter, bg=FARBEN["hintergrund"])
        self.reiter.add(self.mensch_reiter, text="👤 Mensch & Harness")
        self._unten_bauen(agent)
        self._mitte_bauen()
        self.karte.zuruecksetzen(agent)

        root.protocol("WM_DELETE_WINDOW", self._schliessen)
        root.after(50, self._auftraege_abarbeiten)
        self._bereit_fuer_neuen_lauf()
        if beispiel:
            self.beispiel_wahl.current(beispiel)
            self._beispiel_gewaehlt()

    # ------------------------------------------------------------------
    # Aufbau der Oberfläche
    # ------------------------------------------------------------------
    def _oben_bauen(self, alles_erlauben: bool):
        leiste = tk.Frame(self.root, bg=FARBEN["hintergrund"], pady=6, padx=10)
        leiste.pack(fill="x")
        tk.Label(leiste, text="👤 Mensch  ·  ⚙ Harness", font=("Segoe UI", 13, "bold"),
                 fg=FARBEN["mensch_rand"], bg=FARBEN["hintergrund"]).pack(side="left")

        tk.Button(leiste, text="⏻ Beenden", relief="groove", bg="#f8d7da",
                  command=self.beenden).pack(side="right", padx=4)
        tk.Button(leiste, text="❓ Hilfe: So spielst du das LLM", font=SCHRIFT_FETT, bg="#fff3cd",
                  relief="groove", padx=10, command=self.hilfe_oeffnen).pack(side="right", padx=4)
        self.knopf_neu = tk.Button(leiste, text="↻ Neuer Lauf", command=self._neuer_lauf, relief="groove")
        self.knopf_neu.pack(side="right", padx=4)
        self.knopf_abbruch = tk.Button(leiste, text="⏹ Abbrechen", command=self._abbrechen, relief="groove")
        self.knopf_abbruch.pack(side="right", padx=4)
        self.knopf_weg = tk.Button(leiste, text="🗺 Weg anzeigen", command=self._weg_oeffnen, relief="groove")
        self.knopf_weg.pack(side="right", padx=4)

        zeile2 = tk.Frame(self.root, bg=FARBEN["hintergrund"], padx=10)
        zeile2.pack(fill="x")
        tk.Label(zeile2, text="Oben das Team, darunter ein Reiter pro Agent: Dort spielst du sein LLM.",
                 font=SCHRIFT_KLEIN, fg=FARBEN["grau"], bg=FARBEN["hintergrund"]).pack(side="left")
        self.alles_erlauben = tk.BooleanVar(value=alles_erlauben)
        tk.Checkbutton(zeile2, text="Alles erlauben (keine Freigaben)", variable=self.alles_erlauben,
                       bg=FARBEN["hintergrund"]).pack(side="right", padx=8)
        self.zeilen_var = tk.BooleanVar(value=True)
        tk.Checkbutton(zeile2, text="Harness-Meldungen anzeigen", variable=self.zeilen_var,
                       bg=FARBEN["hintergrund"], command=self._zeilen_umschalten).pack(side="right", padx=8)

    def _mitte_bauen(self):
        self.verlauf = Verlauf(self.mensch_reiter)
        self.verlauf.rahmen.pack(fill="both", expand=True, padx=4, pady=(4, 0))

    def _unten_bauen(self, agent: str):
        # Unten im Reiter verankert, damit das Mensch-Feld bei kleinem Fenster sichtbar bleibt
        self.mensch_rahmen = tk.Frame(self.mensch_reiter, bg=FARBEN["mensch"], highlightthickness=3,
                                      highlightbackground=FARBEN["inaktiv"], padx=8, pady=6)
        self.mensch_rahmen.pack(side="bottom", fill="x", padx=4, pady=6)
        tk.Label(self.mensch_rahmen, text="👤 MENSCH", font=("Segoe UI", 11, "bold"),
                 fg=FARBEN["mensch_rand"], bg=FARBEN["mensch"]).pack(anchor="w")

        # Vorgefertigtes Beispiel zum Durchklicken (beispiele.py). Nur vor dem Lauf wählbar.
        zeile_b = tk.Frame(self.mensch_rahmen, bg=FARBEN["mensch"])
        zeile_b.pack(fill="x", pady=(2, 0))
        tk.Label(zeile_b, text="📘 Beispiel:", font=SCHRIFT_FETT, bg=FARBEN["mensch"]).pack(side="left")
        self.beispiel_wahl = ttk.Combobox(zeile_b, state="readonly", width=48,
                                          values=[OHNE_BEISPIEL] + [b.titel for b in BEISPIELE])
        self.beispiel_wahl.current(0)
        self.beispiel_wahl.pack(side="left", padx=(4, 8))
        self.beispiel_wahl.bind("<<ComboboxSelected>>", lambda e: self._beispiel_gewaehlt())
        self.beispiel_hinweis = tk.Label(self.mensch_rahmen, text="", font=SCHRIFT_FETT, fg=BEISPIEL_FARBE,
                                         bg=FARBEN["mensch"], justify="left", anchor="w", wraplength=800)
        self.beispiel_hinweis.pack(anchor="w", fill="x")

        # S1: An welchen Agenten geht der Auftrag? (Nur vor dem Lauf wählbar.)
        zeile = tk.Frame(self.mensch_rahmen, bg=FARBEN["mensch"])
        zeile.pack(fill="x", pady=(2, 0))
        tk.Label(zeile, text="Auftrag an:", font=SCHRIFT_FETT, bg=FARBEN["mensch"]).pack(side="left")
        self.agent_wahl = ttk.Combobox(zeile, values=alle_definitionen(), state="readonly", width=18)
        self.agent_wahl.set(agent)
        self.agent_wahl.pack(side="left", padx=(4, 8))
        self.agent_wahl.bind("<<ComboboxSelected>>", lambda e: self._start_agent_gewaehlt())
        self.agent_info = tk.Label(zeile, text="", font=SCHRIFT_KLEIN, fg=FARBEN["grau"], bg=FARBEN["mensch"],
                                   anchor="w", justify="left", wraplength=560)
        self.agent_info.pack(side="left", fill="x")
        self._agent_info_zeigen()

        # S2: Freigabe direkt hier im Reiter (kein eigenes Dialogfenster). Nur sichtbar, wenn nötig.
        self.freigabe_rahmen = tk.Frame(self.mensch_rahmen, bg="#fff3e0", highlightthickness=2,
                                        highlightbackground=FARBEN["warnung"], padx=8, pady=6)
        self.freigabe_text = tk.Label(self.freigabe_rahmen, text="", font=SCHRIFT_FETT, bg="#fff3e0",
                                      fg=FARBEN["warnung"], justify="left", anchor="w", wraplength=1000)
        self.freigabe_text.pack(anchor="w", fill="x")
        zeile_f = tk.Frame(self.freigabe_rahmen, bg="#fff3e0")
        zeile_f.pack(fill="x", pady=(4, 0))
        self.freigabe_ja = tk.Button(zeile_f, text="✔ Erlauben", bg="#c8e6c9", font=SCHRIFT_FETT,
                                     command=lambda: self._freigabe_antwort(True))
        self.freigabe_ja.pack(side="left")
        tk.Button(zeile_f, text="✘ Ablehnen", bg="#ffcdd2", font=SCHRIFT_FETT,
                  command=lambda: self._freigabe_antwort(False)).pack(side="left", padx=8)
        tk.Label(zeile_f, text="Begründung bei Ablehnung (optional):", bg="#fff3e0",
                 font=SCHRIFT_KLEIN).pack(side="left", padx=(12, 4))
        self.freigabe_grund = tk.Entry(zeile_f, width=40)
        self.freigabe_grund.pack(side="left", fill="x", expand=True)

        self.mensch_hinweis = tk.Label(self.mensch_rahmen, text="", font=SCHRIFT, bg=FARBEN["mensch"],
                                       justify="left", anchor="w", wraplength=800)
        self.mensch_hinweis.pack(anchor="w", fill="x")
        self.mensch_eingabe = tk.Text(self.mensch_rahmen, height=3, wrap="word", font=SCHRIFT)
        self.mensch_eingabe.pack(fill="x", pady=4)
        self.mensch_eingabe.bind("<Return>", lambda e: self._mensch_senden() or "break")
        self.mensch_eingabe.bind("<KP_Enter>", lambda e: self._mensch_senden() or "break")
        self.mensch_eingabe.bind("<Shift-Return>", lambda e: None)  # Umschalt+Enter = neue Zeile
        self.mensch_knopf = tk.Button(self.mensch_rahmen, text="Senden ⏎", command=self._mensch_senden)
        self.mensch_knopf.pack(anchor="e")

    # ------------------------------------------------------------------
    # Verbindung Harness-Thread <-> Fenster-Thread
    # ------------------------------------------------------------------
    def im_fenster(self, funktion, *argumente):
        """Vom HARNESS-Thread aus aufrufen: "Führe das bitte im Fenster-Thread aus."
        (tkinter darf nur aus dem Thread bedient werden, der die Fenster gebaut hat.)"""
        self._auftraege.put((funktion, argumente))

    def _auftraege_abarbeiten(self):
        """Läuft im FENSTER-Thread alle 50 ms und erledigt, was der Harness bestellt hat."""
        try:
            while True:
                funktion, argumente = self._auftraege.get_nowait()
                funktion(*argumente)
        except queue.Empty:
            pass
        self.root.after(50, self._auftraege_abarbeiten)

    def warte_auf(self, seite: str, hinweis: str = "", agent: str | None = None):
        """Vom HARNESS-Thread aus aufrufen: Eingabe freischalten und warten, bis sie kommt.

        seite = "llm"      -> Agenten-Fenster von agent (du als LLM)
                "mensch"   -> Feld »Mensch« im Hauptfenster (Rückfrage)
                "freigabe" -> es ist schon ein Ja/Nein-Dialog offen
        """
        if seite == "llm":
            self.im_fenster(self._llm_freischalten, agent)
        elif seite == "mensch":
            self.im_fenster(self._mensch_freischalten, hinweis, agent)
        antwort = self._antworten.get()  # <- Hier wartet der Harness-Thread.
        if antwort is ABBRUCH:
            raise LaufAbgebrochen()
        return antwort

    def wartet_auf_llm(self, agent: str) -> bool:
        return self._warte_auf == ("llm", agent)

    def llm_hat_geantwortet(self, text: str):
        """Ein Agenten-Fenster meldet deine Antwort -> weiter an den Harness."""
        if self._warte_auf and self._beispiel_schritt("llm", self._warte_auf[1]):
            self._beispiel_weiter()
        self._warte_auf = None
        self._status("⚙ Der Harness arbeitet …")
        self._antworten.put(text)

    # ------------------------------------------------------------------
    # Der Lauf (im Harness-Thread)
    # ------------------------------------------------------------------
    def _lauf_starten(self, auftrag: str):
        agent = self.agent_wahl.get()
        self.lauf_aktiv = True
        self.karte.zuruecksetzen(agent)
        self._antworten = queue.Queue()  # frische Warteschlange, damit kein alter Abbruch übrig ist
        self.weg_datei = None
        if not self.beispiel:
            self.beispiel_hinweis.configure(text="")
        self.agent_wahl.configure(state="disabled")
        self.beispiel_wahl.configure(state="disabled")
        self.knopf_abbruch.configure(state="normal")
        self.knopf_neu.configure(state="disabled")
        self.knopf_weg.configure(state="disabled")
        self._mensch_sperren()
        self._status("⚙ Der Harness startet den MCP-Server (src/index.py) …")
        threading.Thread(target=self._lauf_thread, args=(agent, auftrag, self.alles_erlauben.get()),
                         daemon=True).start()

    def _lauf_thread(self, agent: str, auftrag: str, alles_erlauben: bool):
        try:
            asyncio.run(self._lauf(agent, auftrag, alles_erlauben))
        except LaufAbgebrochen:
            self.im_fenster(self.verlauf.notiz, "FEHLER", "⏹ Abbruch durch den Menschen (S4) – der Agent wurde gestoppt.")
        except Exception as e:  # z. B. MCP-Server startet nicht
            self.im_fenster(self.verlauf.notiz, "FEHLER", f"Fehler: {e}")
        finally:
            self.im_fenster(self._lauf_beendet)

    async def _lauf(self, agent: str, auftrag: str, alles_erlauben: bool):
        """Dasselbe wie main() in agent.py – nur mit den Fenster-Bausteinen."""
        protokoll = FensterProtokoll(self)
        mensch = FensterMensch(protokoll, self, alles_erlauben)
        llm = FensterLLM(self)
        protokoll.schreibe("MENSCH", f"Auftrag: {auftrag}")
        protokoll.schreibe("HARNESS", "Starte MCP-Server (src/index.py) und frage seine Tools ab (tools/list) …")
        async with MCPBruecke() as mcp:
            protokoll.schreibe("MCP", f"Server bietet an: {', '.join(t['name'] for t in mcp.tools)}")
            harness = Harness(llm, mcp, mensch, protokoll)
            try:
                ergebnis = await harness.starte_agent(agent, auftrag)   # die Agenten-Schleife
                mensch.ergebnis_zeigen(ergebnis)
            finally:
                self.weg_datei = harness.weg.speichern(protokoll.datei)
                self.im_fenster(self.verlauf.notiz, "HARNESS", f"Protokoll: {protokoll.datei}")

    # ------------------------------------------------------------------
    # Ein Agent ist dran (aufgerufen über die Warteschlange von FensterLLM)
    # ------------------------------------------------------------------
    def agent_ist_dran(self, agent: str, art: str, vorher: str | None, kette: list,
                       system: str, tools: list, aufruf: int, neue_nachrichten: list):
        """art: "start" (erster Agent), "hin" (neuer Unteragent), "zurueck" (Unteragent fertig),
                "neu" (Agent wird noch einmal beauftragt), "weiter" (derselbe Agent ist wieder dran)"""
        neues_fenster = agent not in self.agenten
        if neues_fenster:
            self.agenten[agent] = AgentFenster(self, agent, len(self.agenten))
        fenster = self.agenten[agent]

        # Team-Karte: Wer ist dran, wer wartet, welche Delegation läuft?
        if art in ("hin", "neu") and len(kette) > 1:
            self.karte.delegation(kette[-2], agent)
            self.karte.setze(kette[-2], "wartet")
        elif art == "zurueck" and vorher:
            self.karte.rueckkehr(vorher, agent)
            self.karte.setze(vorher, "fertig")
        self.karte.setze(agent, "dran")

        # Andere Reiter und den Reiter des Menschen über den Wechsel informieren
        if art == "hin":
            self.agenten[vorher].warten(f"⏳ wartet auf {agent}")
            self.agenten[vorher].verlauf.kasten(
                f"⏳ Du hast an {agent} delegiert", farbe=agent_farbe(agent), text=
                f"Der Harness hat {agent} gestartet – mit eigenem Reiter und eigenem LLM.\n"
                f"Dieser Reiter wartet, bis {agent} fertig ist. Dann geht es hier weiter.")
            self.verlauf.kasten(f"🔀 Harness startet {agent}",
                                f"Auftrag von {vorher}. {agent} bekommt einen eigenen Reiter mit eigenem Kontext.",
                                farbe=agent_farbe(agent))
        elif art == "neu":
            if vorher in self.agenten and vorher != agent:
                self.agenten[vorher].warten(f"⏳ wartet auf {agent}")
            fenster.neu_starten()
            self.verlauf.kasten(f"🔀 Harness startet {agent} NEU",
                                f"Auftrag von {kette[-2] if len(kette) > 1 else 'dem Menschen'}. "
                                f"Sein Reiter wird geleert: neues Gedächtnis.", farbe=agent_farbe(agent))
        elif art == "zurueck":
            if vorher in self.agenten:
                self.agenten[vorher].warten("✔ fertig – Endantwort abgegeben")
            fenster.verlauf.kasten(f"🔙 Zurück bei {agent}",
                                   f"{vorher} ist fertig. Seine Endantwort steht gleich unten als Tool-Ergebnis.",
                                   farbe=agent_farbe(vorher))
            self.verlauf.kasten(f"🔙 {vorher} ist fertig – zurück zu {agent}",
                                f"Die Endantwort von {vorher} geht als Tool-Ergebnis an {agent}.",
                                farbe=agent_farbe(vorher))
        elif art == "start":
            self.verlauf.kasten(f"▶ Harness startet {agent}",
                                f"{agent} bekommt einen eigenen Reiter. Dort spielst du sein LLM.",
                                farbe=agent_farbe(agent))

        fenster.kontext_zeigen(system, tools, aufruf, kette)
        fenster.nachrichten_zeigen(neue_nachrichten, kette, erster_auftrag_vom_menschen=(art == "start"))
        self.aktiver_agent = agent

    def _llm_freischalten(self, agent: str):
        self._warte_auf = ("llm", agent)
        self._mensch_sperren()
        self.agenten[agent].dran()
        self._status(f"🤖 Du bist dran – als LLM von {agent} (in seinem Reiter).")
        schritt = self._beispiel_schritt("llm", agent)
        if schritt:
            self.agenten[agent].vorlage_einfuegen(schritt[2])
            self.agenten[agent].beispiel_zeigen(self._beispiel_text(schritt) + "  →  Enter drücken.")

    # ------------------------------------------------------------------
    # Der Mensch (Hauptfenster)
    # ------------------------------------------------------------------
    def _mensch_freischalten(self, hinweis: str = "", agent: str | None = None):
        if hinweis:
            self._warte_auf = ("mensch", agent)
            if agent in self.agenten:
                self.agenten[agent].warten("⏳ wartet auf den Menschen (Hauptfenster)")
                self.karte.setze(agent, "wartet")
            self.karte.mensch_gefragt(agent, "❓ Rückfrage (frage_mensch)")
            self.verlauf.kasten(
                f"❓ Rückfrage von {agent} – über den Harness",
                f"Das LLM von {agent} hat das Tool frage_mensch aufgerufen. Das ist KEIN MCP-Tool:\n"
                f"Der Harness selbst hält die Agenten-Schleife von {agent} an und gibt die Frage an dich weiter.\n"
                f"Deine Antwort schickt er als Ergebnis von frage_mensch zurück an das LLM von {agent}.",
                art="mensch")
            # Reiter des Menschen anzeigen: Jetzt ist der Mensch dran, nicht das LLM
            self.reiter.select(self.mensch_reiter)
        self.mensch_rahmen.configure(highlightbackground=FARBEN["aktiv"], highlightcolor=FARBEN["aktiv"])
        self.mensch_knopf.configure(state="normal")
        self.mensch_hinweis.configure(text=hinweis or "Schreibe deinen Auftrag an den Agenten.")
        self.mensch_eingabe.focus_set()
        self._status("👤 Der Mensch ist dran (Feld unten).")
        schritt = self._beispiel_schritt("mensch" if hinweis else "auftrag")
        if schritt:
            self.mensch_eingabe.delete("1.0", "end")
            self.mensch_eingabe.insert("1.0", schritt[2])
            self.beispiel_hinweis.configure(text=self._beispiel_text(schritt) + "  →  Enter drücken.")

    def _mensch_sperren(self):
        self.mensch_rahmen.configure(highlightbackground=FARBEN["inaktiv"], highlightcolor=FARBEN["inaktiv"])
        self.mensch_knopf.configure(state="disabled")
        self.mensch_hinweis.configure(text="")

    def _mensch_senden(self):
        text = self.mensch_eingabe.get("1.0", "end").strip()
        if not text:
            return
        if not self.lauf_aktiv:                                    # S1: neuer Auftrag
            if self._beispiel_schritt("auftrag"):
                self._beispiel_weiter()
            self.mensch_eingabe.delete("1.0", "end")
            self._agenten_fenster_schliessen()
            self.verlauf.blase("links", "👤 Mensch: Auftrag", text, "mensch")
            self._lauf_starten(text)
        elif self._warte_auf and self._warte_auf[0] == "mensch":  # S3: Antwort auf eine Rückfrage
            self.mensch_eingabe.delete("1.0", "end")
            self.verlauf.blase("links", "👤 Mensch: Antwort auf die Rückfrage", text, "mensch")
            if self._beispiel_schritt("mensch"):
                self._beispiel_weiter()
            if self._warte_auf[1]:
                self.karte.mensch_antwortet(self._warte_auf[1], "💬 Antwort (Ergebnis von frage_mensch)")
            self._warte_auf = None
            self._mensch_sperren()
            self._status("⚙ Der Harness gibt die Antwort an das LLM weiter …")
            self._antworten.put(text)
        else:
            self._status("Der Mensch ist gerade nicht dran. Achte auf den gelben Rahmen.")

    def freigabe_dialog(self, agent: str, beschreibung: str):
        """S2: Ja/Nein direkt im Reiter des Menschen. Die Antwort geht über die Warteschlange an den Harness."""
        if agent in self.agenten:
            self.agenten[agent].warten("⏳ wartet auf die Freigabe des Menschen")
            self.karte.setze(agent, "wartet")
        self.reiter.select(self.mensch_reiter)
        self._status("⚠ Der Harness fragt den Menschen um Erlaubnis …")
        self._freigabe_agent = agent
        self.karte.mensch_gefragt(agent, "⚠ Freigabe? (add_grade)" if "add_grade" in beschreibung else "⚠ Freigabe?")
        self.freigabe_text.configure(text=f"⚠ FREIGABE NÖTIG (S2)\n{beschreibung}\nDieser Aufruf verändert Daten. Erlauben?")
        self.freigabe_grund.delete(0, "end")
        self.freigabe_rahmen.pack(fill="x", pady=4, before=self.mensch_hinweis)
        self.mensch_rahmen.configure(highlightbackground=FARBEN["aktiv"], highlightcolor=FARBEN["aktiv"])
        schritt = self._beispiel_schritt("freigabe")
        if schritt:
            self.beispiel_hinweis.configure(text=self._beispiel_text(schritt))
        self.freigabe_ja.focus_set()

    def _freigabe_antwort(self, erlaubt: bool):
        grund = "" if erlaubt else self.freigabe_grund.get().strip()
        self.freigabe_rahmen.pack_forget()
        self._mensch_sperren()
        if self._beispiel_schritt("freigabe"):
            self._beispiel_weiter()
        text = "Freigabe erteilt ✔" if erlaubt else f"Freigabe verweigert ✘ {grund}".strip()
        self.karte.mensch_antwortet(self._freigabe_agent, "✔ erlaubt" if erlaubt else "✘ abgelehnt")
        self.verlauf.blase("links", "👤 Mensch: Freigabe (S2)", text, "mensch")
        self._status("⚙ Der Harness macht weiter …")
        self._antworten.put((erlaubt, grund))

    # ------------------------------------------------------------------
    # Hilfe-Fenster
    # ------------------------------------------------------------------
    def hilfe_oeffnen(self):
        if self.hilfe_fenster and self.hilfe_fenster.winfo_exists():
            self.reiter.forget(self.hilfe_fenster)  # neu aufbauen, damit "Deine Tools" aktuell ist
            self.hilfe_fenster.destroy()
        fenster = tk.Frame(self.reiter)            # ein Reiter, kein eigenes Fenster
        self.reiter.add(fenster, text="❓ Hilfe")
        self.reiter.select(fenster)
        self.hilfe_fenster = fenster

        text = tk.Text(fenster, wrap="word", font=SCHRIFT, padx=16, pady=12, relief="flat")
        rollbalken = tk.Scrollbar(fenster, command=text.yview)
        text.configure(yscrollcommand=rollbalken.set)
        rollbalken.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)

        text.tag_configure("h1", font=("Segoe UI", 16, "bold"), foreground=FARBEN["llm_rand"], spacing3=8)
        text.tag_configure("h2", font=("Segoe UI", 12, "bold"), foreground=FARBEN["llm_rand"],
                           spacing1=14, spacing3=4)
        text.tag_configure("text", spacing3=4)
        text.tag_configure("code", font=MONO, background="#eef3fb", lmargin1=16, lmargin2=16,
                           spacing1=2, spacing3=2)
        text.tag_configure("hinweis", background="#fff8e1", lmargin1=8, lmargin2=8, spacing1=6, spacing3=6)

        for nummer, (art, inhalt) in enumerate(HILFE + self._hilfe_eigene_tools()):
            if art == "code":
                marke = f"code{nummer}"  # eigene Marke pro Zeile, damit jeder Klick weiß, was er einfügt
                text.insert("end", inhalt + "\n", ("code", marke))
                text.tag_bind(marke, "<Button-1>", lambda e, c=inhalt: self._beispiel_einfuegen(c))
                text.tag_bind(marke, "<Enter>", lambda e: text.configure(cursor="hand2"))
                text.tag_bind(marke, "<Leave>", lambda e: text.configure(cursor=""))
            elif art == "hinweis":
                text.insert("end", "💡 " + inhalt + "\n", "hinweis")
            else:
                text.insert("end", inhalt + "\n", art)
        text.configure(state="disabled")

    def _beispiel_einfuegen(self, code: str):
        if self.aktiver_agent in self.agenten:
            fenster = self.agenten[self.aktiver_agent]
            fenster.vorlage_einfuegen(code)
            self.reiter.select(fenster.fenster)
            self._status(f"Beispiel ins LLM-Feld von {self.aktiver_agent} übernommen.")
        else:
            self._status("Starte zuerst einen Lauf – dann landet das Beispiel im LLM-Feld des Agenten.")

    def _hilfe_eigene_tools(self) -> list:
        """Zusätzlicher Abschnitt in der Hilfe: die Tools des Agenten, den du gerade spielst."""
        fenster = self.agenten.get(self.aktiver_agent)
        if not fenster or not fenster.tools:
            return [("h2", "Deine Tools in diesem Lauf"),
                    ("text", "Sobald ein Lauf gestartet ist, stehen hier die Tools des Agenten, den du gerade "
                             "spielst, mit ihrer vollständigen Beschreibung. Öffne die Hilfe dann einfach noch einmal.")]
        abschnitt = [("h2", f"Deine Tools als {fenster.name} (vollständige Beschreibung)")]
        for t in fenster.tools:
            schema = t["input_schema"].get("properties", {})
            argumente = "\n".join(f"      {name}: {info.get('type', '?')}"
                                  + (f" – {info['description']}" if info.get("description") else "")
                                  for name, info in schema.items()) or "      (keine Argumente)"
            abschnitt += [("text", f"\n{t['name']}\n{(t['description'] or '').strip()}\n   Argumente:\n{argumente}"),
                          ("code", tool_vorlage(t))]
        return abschnitt

    # ------------------------------------------------------------------
    # Vorgefertigte Beispiele (beispiele.py) – zum Durchklicken
    # ------------------------------------------------------------------
    def _beispiel_gewaehlt(self):
        """Auswahl »Beispiel« geändert: Agent einstellen und den Auftrag ins Feld »Mensch« schreiben."""
        if self.lauf_aktiv:
            return
        nummer = self.beispiel_wahl.current()
        self.beispiel = BEISPIELE[nummer - 1] if nummer > 0 else None
        self.beispiel_nr = 0
        if not self.beispiel:
            self.mensch_eingabe.delete("1.0", "end")
            self.beispiel_hinweis.configure(text="")
            return
        self.agent_wahl.set(self.beispiel.agent)
        self._start_agent_gewaehlt()
        self._mensch_freischalten()   # schreibt den Auftrag (Schritt 1) ins Feld

    def _beispiel_schritt(self, wer: str, agent: str | None = None):
        """Der nächste Schritt des Beispiels – aber nur, wenn er zu dem passt, was gerade dran ist.
        Weicht der Lauf vom Beispiel ab (anderes Tool, Fehler …), wird einfach nichts vorgeschlagen."""
        if not self.beispiel or self.beispiel_nr >= len(self.beispiel.schritte):
            return None
        schritt = self.beispiel.schritte[self.beispiel_nr]
        if schritt[0] == "freigabe" and wer != "freigabe" and self.alles_erlauben.get():
            self.beispiel_nr += 1   # »Alles erlauben«: Es gibt keinen Freigabe-Dialog, Schritt überspringen
            return self._beispiel_schritt(wer, agent)
        if schritt[0] != wer or (agent and schritt[1] != agent):
            return None
        return schritt

    def _beispiel_text(self, schritt) -> str:
        return f"📘 Beispiel, Schritt {self.beispiel_nr + 1}/{len(self.beispiel.schritte)}: {schritt[3]}"

    def _beispiel_weiter(self):
        self.beispiel_nr += 1
        self.beispiel_hinweis.configure(text="")
        if self.beispiel and self.beispiel_nr >= len(self.beispiel.schritte):
            self.beispiel_hinweis.configure(text="📘 Beispiel durchgeklickt. Schau dir mit 🗺 Weg anzeigen den Weg "
                                                 "an. Beim Beenden werden die Noten automatisch zurückgesetzt.")

    # ------------------------------------------------------------------
    # Knöpfe oben
    # ------------------------------------------------------------------
    def ergebnis_auf_karte(self):
        """S5: Das Ergebnis geht an den Menschen – auf der Karte als Pfeil zurück zum Menschen."""
        start = self.karte.start
        self.karte.hin.clear()
        self.karte.zurueck.clear()
        self.karte.ergebnis_an_mensch = True
        self.karte.setze(start, "fertig")

    def agent_card_zeigen(self, agent: str):
        """Klick auf 🪪 in der Team-Karte: die Agent Card (wie bei A2A) in einem eigenen Reiter."""
        if self.card_reiter and self.card_reiter.winfo_exists():
            self.reiter.forget(self.card_reiter)
            self.card_reiter.destroy()
        rahmen = tk.Frame(self.reiter)
        self.reiter.add(rahmen, text=f"🪪 Agent Card: {agent}")
        self.reiter.select(rahmen)
        self.card_reiter = rahmen

        d = lade_definition(agent)
        karte = agent_card(d, self._beispiel_auftraege(agent))
        text = tk.Text(rahmen, wrap="word", font=SCHRIFT, padx=16, pady=12, relief="flat")
        rollbalken = tk.Scrollbar(rahmen, command=text.yview)
        text.configure(yscrollcommand=rollbalken.set)
        rollbalken.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        text.tag_configure("h1", font=("Segoe UI", 15, "bold"), foreground=FARBEN["llm_rand"], spacing3=6)
        text.tag_configure("h2", font=("Segoe UI", 11, "bold"), foreground=FARBEN["llm_rand"], spacing1=12, spacing3=4)
        text.tag_configure("code", font=MONO, background="#eef3fb", lmargin1=12, lmargin2=12)
        text.tag_configure("intern", font=MONO, background="#fff3e0", lmargin1=12, lmargin2=12)
        text.tag_configure("hinweis", background="#fff8e1", lmargin1=8, lmargin2=8, spacing1=4, spacing3=4)
        text.insert("end", f"🪪 Agent Card von {agent}\n", "h1")
        text.insert("end", "Bei A2A (Agent2Agent) stellt sich jeder Agent mit so einer Visitenkarte vor, meist unter "
                           "https://<server>/.well-known/agent-card.json. Andere Agenten lesen sie und wissen dann, "
                           "WAS er kann und WIE man ihn erreicht.\n")
        text.insert("end", "💡 Wir verwenden A2A nicht: Alle Agenten laufen im selben Harness. Diese Karte ist aus "
                           f"definitionen/{agent}.md erzeugt (harness/agent_card.py), die URL ist ausgedacht. "
                           "Bei uns übernimmt die Zeile »beschreibung« die Rolle der Agent Card.\n", "hinweis")
        text.insert("end", "Das steht in der Agent Card (öffentlich)\n", "h2")
        text.insert("end", json.dumps(karte, ensure_ascii=False, indent=2) + "\n", "code")
        text.insert("end", "Das steht NICHT in der Agent Card (bleibt im Inneren)\n", "h2")
        text.insert("end", "Ein anderer Agent erfährt weder den System-Prompt noch die Tools oder Rechte. "
                           "Genau so sieht auch der koordinator von seinen Spezialisten nur Name und Beschreibung.\n")
        text.insert("end", json.dumps(nicht_in_der_karte(d), ensure_ascii=False, indent=2) + "\n", "intern")
        text.configure(state="disabled")
        self._status(f"Agent Card von {agent} angezeigt (Reiter »🪪 Agent Card«).")

    @staticmethod
    def _beispiel_auftraege(agent: str) -> list[str]:
        """Beispiel-Aufträge an diesen Agenten, aus beispiele.py (für das Feld skills[].examples)."""
        auftraege = []
        for b in BEISPIELE:
            if b.agent == agent:
                auftraege.append(b.auftrag)
            for wer, _a, eingabe, _e in b.schritte:
                if wer == "llm" and eingabe.startswith(f"tool delegiere_an_{agent} "):
                    zerlegt = zerlege_llm_eingabe(eingabe)
                    if zerlegt["art"] == "tool":
                        auftraege.append(zerlegt["argumente"].get("auftrag", ""))
        return [a for a in auftraege if a]

    def _karte_klick(self, agent: str):
        """Klick auf einen Agenten in der Team-Karte."""
        if agent in self.agenten:
            self.reiter.select(self.agenten[agent].fenster)
            self._status(f"Reiter von {agent} angezeigt.")
        elif not self.lauf_aktiv:
            self.agent_wahl.set(agent)
            self._start_agent_gewaehlt()
            self._status(f"Der Auftrag geht an {agent}. Schreibe ihn unten ins Feld »Mensch«.")
        else:
            self._status(f"{agent} wurde in diesem Lauf (noch) nicht beauftragt.")

    def _start_agent_gewaehlt(self):
        self._agent_info_zeigen()
        if not self.lauf_aktiv:
            self.karte.zuruecksetzen(self.agent_wahl.get())

    def _agent_info_zeigen(self):
        try:
            self.agent_info.configure(text=lade_definition(self.agent_wahl.get()).beschreibung)
        except Exception:
            self.agent_info.configure(text="")

    def _zeilen_umschalten(self):
        self.harness_zeilen_zeigen = self.zeilen_var.get()

    def _abbrechen(self):
        """S4: Abbruch durch den Menschen. Der Harness bricht ab, sobald er das nächste Mal wartet."""
        if self.lauf_aktiv:
            self._antworten.put(ABBRUCH)
            self._status("⏹ Abbruch angefordert …")

    def _lauf_beendet(self):
        self.lauf_aktiv = False
        self._warte_auf = None
        for fenster in self.agenten.values():
            if not fenster.status.cget("text").startswith("✔"):  # wer nicht fertig wurde (z. B. Abbruch)
                fenster.warten("■ Lauf beendet")
        self.knopf_abbruch.configure(state="disabled")
        self.knopf_neu.configure(state="normal")
        self.knopf_weg.configure(state="normal" if self.weg_datei else "disabled")
        self.agent_wahl.configure(state="readonly")
        self.beispiel_wahl.configure(state="readonly")
        self.freigabe_rahmen.pack_forget()
        if self.beispiel:   # Beispiel vorbei: Auswahl zurücksetzen, man kann es neu wählen
            self.beispiel = None
            self.beispiel_wahl.current(0)
        self.reiter.select(self.mensch_reiter)
        self._mensch_freischalten()
        self.mensch_hinweis.configure(text="Neuer Auftrag? Einfach hier eintippen (die Agenten-Reiter werden "
                                           "dann geschlossen) oder oben ↻ Neuer Lauf für einen leeren Chat.")
        self._status("Lauf beendet. 🗺 Weg anzeigen zeigt den Weg des Laufs als Diagramm.")

    def _neuer_lauf(self):
        if self.lauf_aktiv:
            return
        self.verlauf.leeren()
        self._agenten_fenster_schliessen()
        self._bereit_fuer_neuen_lauf()

    def _agenten_fenster_schliessen(self):
        for fenster in self.agenten.values():
            fenster.schliessen()
        self.agenten.clear()
        self.aktiver_agent = None

    def _bereit_fuer_neuen_lauf(self):
        self.weg_datei = None
        self.knopf_abbruch.configure(state="disabled")
        self.knopf_weg.configure(state="disabled")
        self.verlauf.kasten("Willkommen!",
                            "Wähle unten, an welchen Agenten dein Auftrag geht, und schreibe ihn darunter.\n"
                            "Für jeden Agenten öffnet sich dann ein eigenes Fenster – dort spielst du sein LLM.\n"
                            "❓ Hilfe erklärt alles mit Beispielen.", art="ergebnis")
        self._mensch_freischalten()
        if self.start_auftrag:  # Auftrag von der Kommandozeile
            self.mensch_eingabe.insert("1.0", self.start_auftrag)
            self.start_auftrag = None
            self._mensch_senden()

    def _weg_oeffnen(self):
        if self.weg_datei:
            webbrowser.open(Path(self.weg_datei).as_uri())

    def _status(self, text: str):
        self.status.configure(text=text)

    def beenden(self):
        """Knopf ⏻ Beenden (Hauptfenster und jedes Agenten-Fenster): das ganze Programm beenden.

        Läuft gerade ein Lauf, wird vorher nachgefragt – sonst wäre die bisherige Arbeit weg.
        """
        try:  # die Frage soll über dem Fenster erscheinen, in dem geklickt wurde
            fenster = self.root.focus_get().winfo_toplevel()
        except Exception:
            fenster = self.root
        if self.lauf_aktiv and not messagebox.askyesno(
                "Programm beenden?",
                "Ein Lauf ist noch nicht fertig.\n\nTrotzdem beenden? Der Lauf wird dann abgebrochen.",
                icon="warning", parent=fenster):
            return
        self._schliessen()

    def _schliessen(self):
        if self.lauf_aktiv:
            self._antworten.put(ABBRUCH)
        self.root.destroy()


# ============================================================================
# 8. Start
# ============================================================================
def noten_zuruecksetzen():
    """Setzt beim Beenden die Tabelle noten in schule.db auf den Ausgangsstand zurück.

    So stimmen die Zahlen im Beispiel (Marie: 2,35 -> 2,23) auch beim nächsten Start wieder.
    Die festen Noten kommen aus create_database.py. Bewusst nur die Tabelle noten und kein
    Löschen der Datei: Unter Windows kann der MCP-Server die Datei noch kurz geöffnet haben.
    """
    import importlib.util
    import sqlite3
    pfad = Path(__file__).resolve().parent.parent / "create_database.py"
    try:
        spec = importlib.util.spec_from_file_location("create_database", pfad)
        cd = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cd)
        if not cd.DB_PATH.exists():
            return
        with sqlite3.connect(cd.DB_PATH, timeout=10) as conn:
            conn.execute("DELETE FROM noten")
            conn.executemany(
                "INSERT INTO noten (id, schueler_id, kurs_id, note, datum, art) VALUES (?, ?, ?, ?, ?, ?)",
                cd.NOTEN)
            conn.execute("UPDATE sqlite_sequence SET seq = ? WHERE name = 'noten'", (max(n[0] for n in cd.NOTEN),))
        print(f"✓ Noten in {cd.DB_PATH.name} zurückgesetzt ({len(cd.NOTEN)} Noten, Ausgangsstand).")
    except Exception as fehler:
        print(f"⚠ Noten konnten nicht zurückgesetzt werden ({fehler}). "
              f"Von Hand: python create_database.py")


def main():
    parser = argparse.ArgumentParser(description="Du spielst das LLM – in Chat-Fenstern")
    parser.add_argument("auftrag", nargs="?", help="Auftrag an den Agenten (sonst im Fenster eintippen)")
    parser.add_argument("--agent", default=None,
                        help="an welchen Agenten der Auftrag geht (Name der Definitionsdatei ohne .md, "
                             "Standard: datenbank-analyst)")
    parser.add_argument("--alles-erlauben", action="store_true",
                        help="Keine Freigaben abfragen (lässt sich auch im Fenster umschalten)")
    parser.add_argument("--beispiel", type=int, choices=range(0, len(BEISPIELE) + 1), default=None,
                        help="Vorgefertigtes Beispiel vorauswählen: 0 = keines, "
                             + ", ".join(f"{i} = {b.titel}" for i, b in enumerate(BEISPIELE, 1))
                             + ". Ohne Auftrag und ohne --agent ist Beispiel 1 vorausgewählt.")
    parser.add_argument("--noten-behalten", action="store_true",
                        help="Eingetragene Noten beim Beenden NICHT zurücksetzen")
    args = parser.parse_args()

    # Beim normalen Start (ohne Auftrag, ohne --agent) gleich das erste Beispiel anbieten
    if args.beispiel is None:
        args.beispiel = 1 if (args.auftrag is None and args.agent is None) else 0
    if args.agent is None:
        args.agent = "datenbank-analyst"

    if args.agent not in alle_definitionen():
        print(f"Unbekannter Agent '{args.agent}'. Vorhanden: {', '.join(alle_definitionen())}")
        sys.exit(1)

    root = tk.Tk()
    HauptFenster(root, args.agent, args.auftrag, args.alles_erlauben, args.beispiel)
    try:
        root.mainloop()
    finally:
        # Beenden (Knopf oder Fenster schließen): Noten auf den Ausgangsstand zurücksetzen
        if not args.noten_behalten:
            noten_zuruecksetzen()


if __name__ == "__main__":
    main()
