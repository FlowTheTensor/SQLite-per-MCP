"""
lauf_auswerten.py – alle LLM-Aufrufe einer n8n-Ausführung sichern und lesbar aufbereiten.

Was das Skript macht
--------------------
n8n speichert zu jeder Ausführung, was jeder Knoten bekommen und geliefert hat.
Für die Modell-Knoten (z. B. "LLM koordinator" oder ein gemeinsamer Ollama-Knoten)
steht dort jeder einzelne LLM-Aufruf: der komplette Kontext, den das Modell gesehen
hat, die Antwort und die Token-Zahlen. Das Skript holt diese Daten und schreibt

  laeufe/lauf_<id>.json   die Rohdaten der Ausführung (zum Archivieren)
  laeufe/lauf_<id>.md     Bericht: Tabelle aller Aufrufe, Tokens je Agent,
                          danach jeder Aufruf mit Kontext und Antwort
  laeufe/lauf_<id>.csv    eine Zeile pro Aufruf (für Excel/LibreOffice)

Welcher Agent einen Aufruf gemacht hat, steht in n8n beim Modell-Aufruf als
"previousNode". Das klappt deshalb auch, wenn sich alle Agenten EINEN Modell-Knoten
teilen.

Aufruf
------
  1. In n8n einen API-Schlüssel anlegen: Settings → n8n API → Create an API key
     (Rechte: execution:read und execution:list genügen).
  2. Die Nummer der Ausführung steht im Reiter "Executions" (z. B. #34).

  python lauf_auswerten.py --liste --key <API-SCHLÜSSEL>
  python lauf_auswerten.py --id 34 --key <API-SCHLÜSSEL>
  python lauf_auswerten.py --id 34 --kontext 16000      # Kontextfenster des Modells

  Den Schlüssel kann man statt --key auch in die Umgebungsvariable N8N_API_KEY legen.
  Ohne Netz geht es mit einer schon gespeicherten Datei:
  python lauf_auswerten.py --datei laeufe/lauf_34.json

Nur Python-Standardbibliothek, keine Installation nötig.
"""

import argparse
import csv
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

# ---------------------------------------------------------------- Daten holen


def api_get(url, pfad, key):
    req = urllib.request.Request(url.rstrip("/") + pfad,
                                 headers={"X-N8N-API-KEY": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            sys.exit("n8n lehnt den API-Schlüssel ab (401). Schlüssel prüfen.")
        if e.code == 403:
            sys.exit("Dem API-Schlüssel fehlen Rechte (403). Er braucht execution:read "
                     "(für --liste auch execution:list).")
        if e.code == 404:
            sys.exit(f"Nicht gefunden (404): {pfad}")
        raise
    except urllib.error.URLError as e:
        sys.exit(f"n8n unter {url} nicht erreichbar: {e.reason}")


def entflatten(text):
    """Die interne n8n-Oberfläche speichert Ausführungen im Format 'flatted'
    (alle Objekte in einer Liste, Verweise als Zahl-Strings). Das hier baut
    daraus wieder normales JSON."""
    arr = json.loads(text)
    fertig = {}

    def auf(v):
        if not isinstance(v, str):
            return v
        i = int(v)
        if i in fertig:
            return fertig[i]
        x = arr[i]
        if isinstance(x, dict):
            o = {}
            fertig[i] = o
            for k, w in x.items():
                o[k] = auf(w)
            return o
        if isinstance(x, list):
            o = []
            fertig[i] = o
            o.extend(auf(w) for w in x)
            return o
        return x

    return auf("0")


def kopf_von(roh):
    """Die Ausführung selbst (id, status, data ...). Die öffentliche API liefert sie
    direkt, die interne Oberfläche (/rest/executions/<id>) verpackt sie in "data"."""
    innen = roh.get("data")
    if isinstance(innen, dict) and "resultData" not in innen and "data" in innen:
        return innen
    return roh


def ausfuehrungsdaten(roh):
    """Liefert das 'data'-Objekt mit resultData.runData."""
    daten = kopf_von(roh).get("data")
    if isinstance(daten, str):
        daten = entflatten(daten)
    if not daten or "resultData" not in daten:
        sys.exit("In der Datei stehen keine Ausführungsdaten. Bei der API muss "
                 "includeData=true gesetzt sein.")
    return daten


# ---------------------------------------------------------- LLM-Aufrufe finden


def als_text(m):
    if isinstance(m, str):
        return m
    if isinstance(m, dict):
        rolle = m.get("role") or m.get("type") or ""
        inhalt = m.get("content") or m.get("text") or json.dumps(m, ensure_ascii=False)
        return f"{rolle}: {inhalt}" if rolle else str(inhalt)
    return json.dumps(m, ensure_ascii=False)


def llm_aufrufe(daten):
    aufrufe = []
    for knoten, laeufe in daten["resultData"]["runData"].items():
        for nr, lauf in enumerate(laeufe):
            eingabe = (lauf.get("inputOverride") or {}).get("ai_languageModel")
            if not eingabe:
                continue                # kein Modell-Knoten
            ein = eingabe[0][0]["json"]
            nachrichten = ein.get("messages") or []
            quelle = (lauf.get("source") or [{}])[0] or {}
            aus = ((lauf.get("data") or {}).get("ai_languageModel") or [[{}]])[0]
            aus = (aus[0] if aus else {}).get("json", {}) or {}
            texte, gruende = [], []
            for gen in (aus.get("response") or {}).get("generations") or []:
                for g in gen:
                    texte.append(g.get("text") or "")
                    grund = (g.get("generationInfo") or {}).get("finish_reason")
                    if grund:
                        gruende.append(grund)
            nutzung = aus.get("tokenUsage") or aus.get("tokenUsageEstimate") or {}
            fehler = lauf.get("error")
            aufrufe.append({
                "start": lauf.get("startTime", 0),
                "dauer_s": round((lauf.get("executionTime") or 0) / 1000, 1),
                "agent": quelle.get("previousNode") or knoten,
                "modellknoten": knoten,
                "modell": ((ein.get("options") or {}).get("model")
                           or (ein.get("options") or {}).get("model_name") or ""),
                "kontext": "\n".join(als_text(m) for m in nachrichten),
                "geschaetzt": ein.get("estimatedTokens") or 0,
                "prompt_tokens": nutzung.get("promptTokens"),
                "antwort_tokens": nutzung.get("completionTokens"),
                "antwort": "\n".join(t for t in texte if t),
                "ende": ", ".join(gruende),
                "fehler": (fehler.get("message") if isinstance(fehler, dict) else fehler) or "",
            })
    aufrufe.sort(key=lambda a: a["start"])
    for i, a in enumerate(aufrufe, 1):
        a["nr"] = i
    return aufrufe


# ---------------------------------------------------------------- Ausgabe


def zeit(ms):
    return dt.datetime.fromtimestamp(ms / 1000).strftime("%H:%M:%S") if ms else ""


def balken(wert, maximum, breite=24):
    n = round(breite * wert / maximum) if maximum else 0
    return "█" * n + "░" * (breite - n)


def zaun(text):
    """Code-Block, der auch funktioniert, wenn im Text selbst ``` vorkommt."""
    z = "````" if "```" in text else "```"
    return f"{z}text\n{text}\n{z}"


def bericht(info, aufrufe, kontextfenster):
    agenten = {}
    for a in aufrufe:
        s = agenten.setdefault(a["agent"], {"n": 0, "summe": 0, "max": 0, "prompt": 0, "antwort": 0})
        s["n"] += 1
        s["summe"] += a["geschaetzt"]
        s["max"] = max(s["max"], a["geschaetzt"])
        s["prompt"] += a["prompt_tokens"] or 0
        s["antwort"] += a["antwort_tokens"] or 0
    gesamt = sum(a["geschaetzt"] for a in aufrufe)
    groesster = max((a["geschaetzt"] for a in aufrufe), default=0)
    hat_echte = any(a["prompt_tokens"] for a in aufrufe)

    z = [f"# n8n-Ausführung #{info['id']}: {len(aufrufe)} LLM-Aufrufe", ""]
    z.append(f"- Workflow: **{info['workflow']}**")
    z.append(f"- Gestartet: {info['start']} · Dauer: {info['dauer']} · Status: {info['status']}")
    modelle = sorted({a["modell"] for a in aufrufe if a["modell"]})
    if modelle:
        z.append(f"- Modell: {', '.join(modelle)}")
    z.append(f"- Summe aller Kontexte (geschätzt): **{gesamt:,} Tokens**".replace(",", "."))
    z.append(f"- Größter einzelner Kontext: **{groesster:,} Tokens**".replace(",", ".")
             + (f" von {kontextfenster:,} im Kontextfenster ({100 * groesster / kontextfenster:.0f} %)"
                .replace(",", ".") if kontextfenster else ""))
    z += ["", "Jeder Agent hat seinen eigenen Verlauf. Das Modell sieht bei einem Aufruf nur den",
          "Kontext dieses einen Agenten, nie die Summe. Deshalb zählt für das Kontextfenster",
          "die Spalte „größter Kontext“, nicht die Gesamtsumme.", ""]

    z += ["## Tokens je Agent", "",
          "| Agent | Aufrufe | Kontext summiert | größter Kontext | Anteil |"
          + (" Prompt-Tokens (Modell) | Antwort-Tokens |" if hat_echte else ""),
          "|---|---:|---:|---:|---|" + ("---:|---:|" if hat_echte else "")]
    for name, s in sorted(agenten.items(), key=lambda x: -x[1]["summe"]):
        zeile = (f"| {name} | {s['n']} | {s['summe']} | {s['max']} | "
                 f"`{balken(s['summe'], gesamt)}` {100 * s['summe'] / gesamt if gesamt else 0:.0f} % |")
        if hat_echte:
            zeile += f" {s['prompt']} | {s['antwort']} |"
        z.append(zeile)
    z.append(f"| **gesamt** | **{len(aufrufe)}** | **{gesamt}** | **{groesster}** | |"
             + (f" **{sum(s['prompt'] for s in agenten.values())}** | "
                f"**{sum(s['antwort'] for s in agenten.values())}** |" if hat_echte else ""))

    z += ["", "## Ablauf", "",
          "| Nr | Uhrzeit | Agent | Kontext (geschätzt) | Dauer | Ende | Antwort (Anfang) |",
          "|---:|---|---|---:|---:|---|---|"]
    for a in aufrufe:
        kurz = (a["fehler"] and "FEHLER: " + a["fehler"]) or a["antwort"] or "(nur Tool-Aufruf)"
        kurz = " ".join(kurz.split())[:70].replace("|", "\\|")
        z.append(f"| [{a['nr']}](#aufruf-{a['nr']}) | {zeit(a['start'])} | {a['agent']} | "
                 f"{a['geschaetzt']} | {a['dauer_s']} s | {a['ende']} | {kurz} |")

    z += ["", "## Die Aufrufe im Einzelnen", "",
          "Bei jedem Aufruf steht zuerst, was seit dem letzten Aufruf DESSELBEN Agenten neu im",
          "Kontext dazugekommen ist. Der komplette Kontext ist aufklappbar.", ""]
    letzter = {}
    for a in aufrufe:
        z.append(f'<a id="aufruf-{a["nr"]}"></a>')
        z.append(f"### Aufruf {a['nr']} · {a['agent']} · {a['geschaetzt']} Tokens · {zeit(a['start'])}")
        z.append("")
        vorher = letzter.get(a["agent"])
        if vorher and a["kontext"].startswith(vorher):
            neu = a["kontext"][len(vorher):].strip("\n")
            z += [f"**Neu im Kontext** (seit dem letzten Aufruf von {a['agent']}):", "",
                  zaun(neu or "(nichts)"), ""]
        elif not vorher:
            z += [f"Erster Aufruf von {a['agent']}: der Kontext beginnt hier.", ""]
        letzter[a["agent"]] = a["kontext"]
        z += ["<details><summary>Kompletter Kontext, den das Modell gesehen hat</summary>", "",
              zaun(a["kontext"]), "", "</details>", ""]
        if a["fehler"]:
            z += [f"**Fehler:** {a['fehler']}", ""]
        z += ["**Antwort des Modells**" + (f" (Ende: {a['ende']})" if a["ende"] else "") + ":", "",
              zaun(a["antwort"] or "(kein Text – das Modell hat nur ein Tool aufgerufen; welches, "
                                   "steht im Kontext des nächsten Aufrufs dieses Agenten)"), ""]
    return "\n".join(z)


def csv_schreiben(pfad, aufrufe):
    felder = ["nr", "start", "agent", "modellknoten", "modell", "geschaetzt", "prompt_tokens",
              "antwort_tokens", "dauer_s", "ende", "fehler", "antwort", "kontext"]
    with open(pfad, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=felder, delimiter=";")
        w.writeheader()
        for a in aufrufe:
            zeile = {k: a[k] for k in felder}
            zeile["start"] = zeit(a["start"])
            w.writerow(zeile)


# ---------------------------------------------------------------- Hauptprogramm


def main():
    p = argparse.ArgumentParser(description="LLM-Aufrufe einer n8n-Ausführung sichern und aufbereiten")
    p.add_argument("--id", help="Nummer der Ausführung (Reiter Executions in n8n)")
    p.add_argument("--datei", help="schon gespeicherte Ausführung (JSON) statt n8n abfragen")
    p.add_argument("--liste", action="store_true", help="die letzten Ausführungen auflisten")
    p.add_argument("--url", default=os.environ.get("N8N_URL", "http://localhost:5678"))
    p.add_argument("--key", default=os.environ.get("N8N_API_KEY"), help="n8n-API-Schlüssel")
    p.add_argument("--kontext", type=int, default=0,
                   help="Kontextfenster des Modells in Tokens, z. B. 16000")
    p.add_argument("--ziel", default=str(Path(__file__).resolve().parent / "laeufe"),
                   help="Ordner für die Ausgabe (Standard: n8n/laeufe)")
    a = p.parse_args()

    if not a.datei and not a.key:
        sys.exit("API-Schlüssel fehlt: --key angeben oder N8N_API_KEY setzen "
                 "(n8n: Settings → n8n API → Create an API key).")

    if a.liste:
        antwort = api_get(a.url, "/api/v1/executions?limit=20", a.key)
        for e in antwort.get("data", []):
            print(f"#{e['id']:>5}  {e.get('status', ''):9} {e.get('startedAt', '')[:19]}  "
                  f"Workflow {e.get('workflowId')}")
        return

    ziel = Path(a.ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    if a.datei:
        roh = json.loads(Path(a.datei).read_text(encoding="utf-8"))
    elif a.id:
        roh = api_get(a.url, f"/api/v1/executions/{a.id}?includeData=true", a.key)
    else:
        sys.exit("Bitte --id, --datei oder --liste angeben.")

    daten = ausfuehrungsdaten(roh)
    kopf = kopf_von(roh)
    eid = str(kopf.get("id") or a.id or Path(a.datei).stem)
    start = kopf.get("startedAt") or ""
    stop = kopf.get("stoppedAt") or ""
    dauer = ""
    if start and stop:
        s = (dt.datetime.fromisoformat(stop.replace("Z", "+00:00"))
             - dt.datetime.fromisoformat(start.replace("Z", "+00:00"))).total_seconds()
        dauer = f"{int(s // 60)} min {int(s % 60)} s"
    if start:
        start = dt.datetime.fromisoformat(start.replace("Z", "+00:00")).astimezone() \
            .strftime("%d.%m.%Y %H:%M")
    info = {"id": eid, "workflow": (kopf.get("workflowData") or {}).get("name", kopf.get("workflowId", "?")),
            "start": start, "dauer": dauer, "status": kopf.get("status", "?")}

    aufrufe = llm_aufrufe(daten)
    if not aufrufe:
        sys.exit("In dieser Ausführung wurde kein LLM-Aufruf gefunden.")

    if not a.datei:
        (ziel / f"lauf_{eid}.json").write_text(json.dumps(roh, ensure_ascii=False, indent=1),
                                              encoding="utf-8")
    (ziel / f"lauf_{eid}.md").write_text(bericht(info, aufrufe, a.kontext), encoding="utf-8")
    csv_schreiben(ziel / f"lauf_{eid}.csv", aufrufe)

    print(f"{len(aufrufe)} LLM-Aufrufe in Ausführung #{eid}:")
    summen = {}
    for x in aufrufe:
        summen.setdefault(x["agent"], []).append(x["geschaetzt"])
    for name, werte in summen.items():
        print(f"  {name:20} {len(werte):3} Aufrufe  {sum(werte):7} Tokens summiert, "
              f"größter Kontext {max(werte)}")
    print(f"Geschrieben nach {ziel}: lauf_{eid}.md, lauf_{eid}.csv"
          + ("" if a.datei else f", lauf_{eid}.json"))


if __name__ == "__main__":
    main()
