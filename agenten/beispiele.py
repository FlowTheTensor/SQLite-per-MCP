"""
Vorgefertigte Beispiele für llm_spielen.py – zum "Durchklicken".

Ein Beispiel ist ein kompletter Lauf, Schritt für Schritt aufgeschrieben:
was der Mensch eintippt, was du als LLM antwortest und wo der Mensch freigeben muss.
Wählt man im Hauptfenster ein Beispiel aus, steht in jedem Fenster schon die passende
Eingabe im Feld. Man liest sie, versteht sie und drückt Enter. Ändern darf man sie trotzdem.

Ein Schritt ist ein Tupel (wer, agent, eingabe, erklaerung):
    wer = "auftrag"   der Mensch gibt den Auftrag (Hauptfenster, Feld »Mensch«)
          "llm"       du als LLM von <agent> (Agenten-Fenster)
          "mensch"    der Mensch beantwortet eine Rückfrage (Hauptfenster)
          "freigabe"  der Mensch klickt im Freigabe-Dialog auf Ja (keine Eingabe)

Die Zahlen in den Endantworten passen zur frisch erzeugten Datenbank
(python create_database.py). Wer schon Noten eingetragen hat, setzt sie vorher zurück.
"""

from dataclasses import dataclass


@dataclass
class Beispiel:
    titel: str
    agent: str        # an welchen Agenten der Auftrag geht
    schritte: list    # Liste von (wer, agent, eingabe, erklaerung)

    @property
    def auftrag(self) -> str:
        return self.schritte[0][2]


NOTE_EINTRAGEN = Beispiel(
    titel="Marie (10a) eine 2 in Informatik eintragen",
    agent="notenverwalter",
    schritte=[
        ("auftrag", None,
         "Trage Marie aus der 10a eine 2 in Informatik ein und berechne, wie sich ihr Notenschnitt "
         "in Informatik dadurch ändert.",
         "Der Mensch gibt den Auftrag an den notenverwalter. Der darf Noten nur mit Freigabe eintragen."),
        ("llm", "notenverwalter",
         "tool query_database {\"query\": \"SELECT id, vorname, nachname, klasse FROM schueler "
         "WHERE vorname = 'Marie' AND klasse = '10a'\"}",
         "Zuerst die id von Marie herausfinden. Eine id wird nie geraten (siehe System-Prompt)."),
        ("llm", "notenverwalter",
         "tool query_database {\"query\": \"SELECT id, fach, klasse FROM kurse "
         "WHERE fach = 'Informatik' AND klasse = '10a'\"}",
         "Marie hat die id 18. Jetzt die id des Kurses Informatik in der 10a."),
        ("llm", "notenverwalter",
         "tool query_database {\"query\": \"SELECT COUNT(*) AS anzahl, ROUND(AVG(note), 2) AS schnitt "
         "FROM noten WHERE schueler_id = 18 AND kurs_id = 2\"}",
         "Kurs 2. Bevor etwas eingetragen wird: Wie ist der Schnitt JETZT? Sonst kann man später nichts vergleichen."),
        ("llm", "notenverwalter",
         "tool frage_mensch {\"frage\": \"Soll die 2 als mündliche Note oder als Schulaufgabe "
         "eingetragen werden?\"}",
         "Im Auftrag fehlt die Art der Note. Laut System-Prompt fragt der Agent dann nach, statt zu raten."),
        ("mensch", None,
         "mündlich",
         "Rückfrage des Agenten: Der Mensch antwortet im Hauptfenster."),
        ("llm", "notenverwalter",
         "tool add_grade {\"schueler_id\": 18, \"kurs_id\": 2, \"note\": 2.0, \"art\": \"mündlich\"}",
         "Jetzt sind alle Angaben eindeutig. add_grade verändert Daten, darum fragt der Harness gleich den Menschen."),
        ("freigabe", None, "",
         "Freigabe (S2): Im Dialog auf »Ja« klicken. Erst dann führt der Harness add_grade aus."),
        ("llm", "notenverwalter",
         "tool query_database {\"query\": \"SELECT COUNT(*) AS anzahl, ROUND(AVG(note), 2) AS schnitt "
         "FROM noten WHERE schueler_id = 18 AND kurs_id = 2\"}",
         "Eingetragen. Dieselbe Abfrage noch einmal: Wie ist der Schnitt NACH dem Eintragen?"),
        ("llm", "notenverwalter",
         "Für Marie Hartmann (10a, id 18) ist in Informatik (Kurs 2) eine 2,0 als mündliche Note eingetragen. "
         "Ihr Notenschnitt in Informatik ändert sich dadurch von 2,35 (2 Noten) auf 2,23 (3 Noten), "
         "er wird also um 0,12 besser.",
         "Endantwort ohne »tool«. Prüfe: Stimmen die Zahlen mit den beiden Tool-Ergebnissen links überein?"),
    ],
)

BEISPIELE = [NOTE_EINTRAGEN]
