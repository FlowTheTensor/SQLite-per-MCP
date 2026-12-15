"""
Vorgefertigte Beispiele für llm_spielen.py – zum "Durchklicken".

Ein Beispiel ist ein kompletter Lauf, Schritt für Schritt aufgeschrieben:
was der Mensch eintippt, was du als LLM antwortest und wo der Mensch freigeben muss.
Wählt man im Reiter »Mensch« ein Beispiel aus, steht in jedem Reiter schon die passende
Eingabe im Feld. Man liest sie, versteht sie und drückt Enter. Ändern darf man sie trotzdem.

Ein Schritt ist ein Tupel (wer, agent, eingabe, erklaerung):
    wer = "auftrag"   der Mensch gibt den Auftrag (Reiter »Mensch«)
          "llm"       du als LLM von <agent> (Reiter des Agenten)
          "mensch"    der Mensch beantwortet eine Rückfrage (Reiter »Mensch«)
          "freigabe"  der Mensch klickt bei der Freigabe auf »✔ Erlauben« (keine Eingabe)

Die Zahlen in den Endantworten passen zur frisch erzeugten Datenbank
(python create_database.py). llm_spielen.py setzt die Noten beim Beenden automatisch zurück.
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
    titel="Team: Marie (10a) eine 2 in Informatik eintragen",
    agent="koordinator",
    schritte=[
        ("auftrag", None,
         "Trage Marie aus der 10a eine 2 in Informatik ein und berechne, wie sich ihr Notenschnitt "
         "in Informatik dadurch ändert.",
         "Der Mensch gibt den Auftrag an den koordinator. Der hat selbst keinen Zugriff auf die Datenbank, "
         "er verteilt die Arbeit an sein Team."),

        # --- koordinator: Rückfrage ---
        ("llm", "koordinator",
         "tool frage_mensch {\"frage\": \"Soll die 2 als mündliche Note oder als Schulaufgabe eingetragen werden?\"}",
         "Im Auftrag fehlt die Art der Note. Der koordinator fragt nach, statt zu raten. frage_mensch ist ein "
         "Tool des HARNESS (kein MCP-Tool): Der Harness hält die Schleife an und gibt die Frage an den Menschen."),
        ("mensch", None,
         "mündlich",
         "Der Harness zeigt dir die Rückfrage des koordinators (auf der Karte: lila Bogen). Deine Antwort "
         "schickt er als Ergebnis von frage_mensch zurück an das LLM des koordinators."),

        # --- datenbank-analyst: Schülerin finden, Schnitt vorher ---
        ("llm", "koordinator",
         "tool delegiere_an_datenbank-analyst {\"auftrag\": \"Finde in der Schul-Datenbank die Schülerin Marie "
         "aus der Klasse 10a (id, Vor- und Nachname) und die id des Kurses Informatik der Klasse 10a. Ermittle "
         "außerdem ihren aktuellen Notenschnitt in Informatik (Anzahl Noten und Schnitt auf zwei Stellen). "
         "Gib die SQL-Abfragen mit an.\"}",
         "Teilaufgabe 1 an den datenbank-analyst: Wer ist Marie, welcher Kurs, wie ist der Schnitt VORHER? "
         "Der Analyst sieht den Verlauf nicht, darum muss im Auftrag alles stehen."),
        ("llm", "datenbank-analyst",
         "tool query_database {\"query\": \"SELECT id, vorname, nachname, klasse FROM schueler "
         "WHERE vorname = 'Marie' AND klasse = '10a'\"}",
         "Jetzt bist du der datenbank-analyst (eigener Reiter, eigenes LLM, eigener Kontext). Zuerst Maries id."),
        ("llm", "datenbank-analyst",
         "tool query_database {\"query\": \"SELECT id, fach, klasse FROM kurse "
         "WHERE fach = 'Informatik' AND klasse = '10a'\"}",
         "Marie Hartmann hat die id 18. Jetzt die id des Kurses Informatik in der 10a."),
        ("llm", "datenbank-analyst",
         "tool query_database {\"query\": \"SELECT COUNT(*) AS anzahl, ROUND(AVG(note), 2) AS schnitt "
         "FROM noten WHERE schueler_id = 18 AND kurs_id = 2\"}",
         "Kurs 2. Jetzt der Schnitt von Marie in Informatik, bevor etwas eingetragen wird."),
        ("llm", "datenbank-analyst",
         "Marie Hartmann (Klasse 10a) hat die schueler_id 18. Der Kurs Informatik der 10a hat die kurs_id 2. "
         "Ihr aktueller Schnitt in Informatik: 2,35 aus 2 Noten.\n"
         "SQL: SELECT id, vorname, nachname, klasse FROM schueler WHERE vorname = 'Marie' AND klasse = '10a'; "
         "SELECT id, fach, klasse FROM kurse WHERE fach = 'Informatik' AND klasse = '10a'; "
         "SELECT COUNT(*) AS anzahl, ROUND(AVG(note), 2) AS schnitt FROM noten WHERE schueler_id = 18 AND kurs_id = 2",
         "Endantwort des Analysten (ohne »tool«). Sie geht an den koordinator zurück, nicht an den Menschen."),

        # --- notenverwalter: Note eintragen ---
        ("llm", "koordinator",
         "tool delegiere_an_notenverwalter {\"auftrag\": \"Trage für Marie Hartmann (Klasse 10a, schueler_id 18) "
         "im Kurs Informatik der 10a (kurs_id 2) die Note 2,0 als mündliche Note ein.\"}",
         "Zurück beim koordinator: Die Antwort des Analysten steht links. Teilaufgabe 2 an den notenverwalter, "
         "nur er darf Noten eintragen."),
        ("llm", "notenverwalter",
         "tool query_database {\"query\": \"SELECT s.id, s.vorname, s.nachname, s.klasse, k.id AS kurs_id, k.fach "
         "FROM schueler s JOIN kurse k ON k.klasse = s.klasse WHERE s.id = 18 AND k.id = 2\"}",
         "Jetzt bist du der notenverwalter. Sein System-Prompt sagt: ids immer selbst prüfen. "
         "Passen Schülerin und Kurs zusammen?"),
        ("llm", "notenverwalter",
         "tool add_grade {\"schueler_id\": 18, \"kurs_id\": 2, \"note\": 2.0, \"art\": \"mündlich\"}",
         "Marie (18) ist in der 10a, Kurs 2 ist Informatik 10a. Jetzt eintragen. add_grade verändert Daten, "
         "darum fragt der Harness gleich den Menschen."),
        ("freigabe", None, "",
         "Freigabe (S2): Auf »✔ Erlauben« klicken. Erst dann führt der Harness add_grade aus."),
        ("llm", "notenverwalter",
         "Eingetragen: Note 2,0 (mündlich) für Marie Hartmann (10a, schueler_id 18) in Informatik (kurs_id 2).",
         "Endantwort des notenverwalters an den koordinator."),

        # --- datenbank-analyst noch einmal: Schnitt nachher ---
        ("llm", "koordinator",
         "tool delegiere_an_datenbank-analyst {\"auftrag\": \"Ermittle den aktuellen Notenschnitt der Schülerin "
         "Marie Hartmann (schueler_id 18) im Kurs Informatik der Klasse 10a (kurs_id 2): Anzahl Noten und Schnitt "
         "auf zwei Stellen. Gib die SQL-Abfrage mit an.\"}",
         "Die Note ist eingetragen. Den neuen Schnitt rechnet der koordinator NICHT selbst: Er hat keine Datenbank, "
         "und jede Zahl soll aus einer Abfrage stammen. Also noch einmal an den datenbank-analyst."),
        ("llm", "datenbank-analyst",
         "tool query_database {\"query\": \"SELECT COUNT(*) AS anzahl, ROUND(AVG(note), 2) AS schnitt "
         "FROM noten WHERE schueler_id = 18 AND kurs_id = 2\"}",
         "Der datenbank-analyst ist NEU gestartet: Sein Reiter ist leer, er weiß nichts mehr vom ersten Auftrag. "
         "Alles Nötige steht im neuen Auftrag."),
        ("llm", "datenbank-analyst",
         "Der aktuelle Notenschnitt von Marie Hartmann (schueler_id 18) in Informatik 10a (kurs_id 2) ist 2,23 "
         "aus 3 Noten.\n"
         "SQL: SELECT COUNT(*) AS anzahl, ROUND(AVG(note), 2) AS schnitt FROM noten WHERE schueler_id = 18 AND kurs_id = 2",
         "Endantwort des Analysten an den koordinator."),

        # --- pruefer: beide Zahlen unabhängig prüfen ---
        ("llm", "koordinator",
         "tool delegiere_an_pruefer {\"auftrag\": \"Prüfe mit eigenen Abfragen: Marie Hartmann (Klasse 10a) hatte "
         "in Informatik vorher 2 Noten mit dem Schnitt 2,35. Jetzt wurde eine 2,0 (mündlich) eingetragen, und sie "
         "hat jetzt 3 Noten mit dem Schnitt 2,23. Stimmt das?\"}",
         "Beide Zahlen kamen vom datenbank-analyst. Wichtige Zahlen lässt der koordinator trotzdem vom pruefer "
         "kontrollieren (Vier-Augen-Prinzip)."),
        ("llm", "pruefer",
         "tool query_database {\"query\": \"SELECT GROUP_CONCAT(n.note, ' / ') AS noten, COUNT(*) AS anzahl, "
         "ROUND(AVG(n.note), 2) AS schnitt FROM noten n JOIN schueler s ON s.id = n.schueler_id "
         "JOIN kurse k ON k.id = n.kurs_id WHERE s.vorname = 'Marie' AND s.klasse = '10a' "
         "AND k.fach = 'Informatik'\"}",
         "Jetzt bist du der pruefer. Er übernimmt keine ids, sondern sucht selbst über Name, Klasse und Fach."),
        ("llm", "pruefer",
         "BESTÄTIGT. Marie Hartmann (10a) hat in Informatik jetzt 3 Noten (2,7 / 2,0 / 2,0), Schnitt 2,23. "
         "Ohne die neue 2,0 waren es 2 Noten mit dem Schnitt 2,35.\n"
         "SQL: SELECT GROUP_CONCAT(n.note, ' / '), COUNT(*), ROUND(AVG(n.note), 2) FROM noten n "
         "JOIN schueler s ON s.id = n.schueler_id JOIN kurse k ON k.id = n.kurs_id "
         "WHERE s.vorname = 'Marie' AND s.klasse = '10a' AND k.fach = 'Informatik'",
         "Endantwort des pruefers. Prüfe selbst: Stimmen die Zahlen mit dem Tool-Ergebnis links?"),

        # --- koordinator: Ergebnis an den Menschen ---
        ("llm", "koordinator",
         "Erledigt: Marie Hartmann (10a) hat in Informatik eine 2,0 als mündliche Note bekommen. Ihr Notenschnitt "
         "in Informatik ändert sich dadurch von 2,35 (2 Noten) auf 2,23 (3 Noten), er wird also um 0,12 besser.\n"
         "Beteiligt: datenbank-analyst (Schülerin, Kurs, Schnitt vorher und nachher), notenverwalter (Note eingetragen "
         "nach deiner Freigabe), pruefer (neuen Schnitt unabhängig bestätigt).",
         "Endantwort des koordinators an den Menschen, mit den Beiträgen des Teams."),
    ],
)

BEISPIELE = [NOTE_EINTRAGEN]
