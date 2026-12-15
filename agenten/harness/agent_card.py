"""
Agent Card – so würde sich ein Agent im Protokoll A2A (Agent2Agent) vorstellen.

Was ist eine Agent Card?
    In A2A laufen Agenten als eigene Server, oft bei verschiedenen Besitzern.
    Damit ein anderer Agent weiß, WAS ein Agent kann und WIE man ihn erreicht,
    veröffentlicht jeder Agent eine "Visitenkarte" als JSON, meist unter
        https://<server>/.well-known/agent-card.json
    Felder (A2A-Spezifikation 1.0, Nachricht AgentCard in specification/a2a.proto):
        name, description         wer bin ich, was kann ich
        supportedInterfaces       unter welcher URL und mit welchem Protokoll man mich erreicht
        provider, version         wem gehöre ich, welche Version
        capabilities              z. B. streaming, pushNotifications
        defaultInputModes/...     welche Formate ich annehme und liefere (z. B. text/plain)
        skills                    meine Fähigkeiten mit Beschreibung, Stichworten, Beispielen

Warum gibt es das hier, obwohl wir A2A gar nicht verwenden?
    Unsere Agenten laufen alle im selben Harness, Delegation ist ein Funktionsaufruf.
    Die Rolle der Agent Card übernimmt bei uns die Zeile 'beschreibung' in der
    Definitionsdatei: Sie landet in der Tool-Beschreibung von delegiere_an_<agent>.
    Die Karte unten wird nur zur ANSCHAUUNG aus der Definitionsdatei erzeugt.
    Die URL ist ausgedacht: Es gibt keinen Server, der sie ausliefert.

Wichtig für den Unterricht: Was steht NICHT in der Agent Card?
    System-Prompt, Tools, Rechte, Schrittlimit. Ein fremder Agent sieht nur die
    Visitenkarte, nicht das Innere. Genau so sieht auch unser Koordinator von
    seinen Spezialisten nur Name und Beschreibung.
"""

from .definition import AgentDefinition

A2A_VERSION = "1.0"


def agent_card(d: AgentDefinition, beispiele: list[str] | None = None) -> dict:
    """Baut aus einer Definitionsdatei eine Agent Card im Format von A2A 1.0 (JSON-Schreibweise)."""
    stichworte = ["schule", "notendatenbank"]
    if d.tools or d.tools_mit_freigabe:
        stichworte.append("sql")
    if d.tools_mit_freigabe:
        stichworte.append("schreibt-daten")
    if d.delegiert_an:
        stichworte.append("koordiniert")
    skill = {
        "id": d.name,
        "name": d.name.replace("-", " ").title(),
        "description": d.beschreibung,
        "tags": stichworte,
    }
    if beispiele:
        skill["examples"] = beispiele
    return {
        "name": d.name,
        "description": d.beschreibung,
        "supportedInterfaces": [{
            "url": f"https://agenten.schule.example/a2a/{d.name}",   # ausgedacht, nur zur Anschauung
            "protocolBinding": "JSONRPC",
            "protocolVersion": A2A_VERSION,
        }],
        "provider": {
            "organization": "SQLite-per-MCP (Unterrichtsprojekt)",
            "url": "https://github.com/FlowTheTensor/SQLite-per-MCP",
        },
        "version": "1.0.0",
        "capabilities": {"streaming": False, "pushNotifications": False},
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "skills": [skill],
    }


def nicht_in_der_karte(d: AgentDefinition) -> dict:
    """Was ein anderer Agent über A2A NICHT erfährt: das Innere aus der Definitionsdatei."""
    erste_zeile = next((z.strip() for z in d.system_prompt.splitlines() if z.strip()), "")
    return {
        "system_prompt (Anfang)": erste_zeile,
        "tools": d.tools,
        "tools_mit_freigabe": d.tools_mit_freigabe,
        "mensch_fragen": d.mensch_fragen,
        "delegiert_an": d.delegiert_an,
        "max_schritte": d.max_schritte,
    }
