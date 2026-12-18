"""
Template generico per la richiesta di aggiunta nuovi servizi richiesti utente
"""

import datetime

"""
1. Description of the service: the dashboard builds the configuration form from here
"""
SERVICE = {
    # Nome del servizio da aggiungere
    "name": "Rate of change",
    # descrizione di cosa fa il servizio
    "description": "How fast a parameter is changing (units per minute) over a time window",
    # quanti parametri riceve dal profilo DR
    "min_inputs": 1,
    # paramatri da aggiungere al servizio, se non presenti nella parameter list aggiunti, mediante admin
    "parameters": {"Capacità": {"type": "float", "unit": "L"}},
    # impostazioni che l'utente compila nel form (nel codice: params["minutes"])
    "params": [
        {"name": "minutes", "type": "int", "default": 30, "min": 1, "label": "Time window (minutes)"},
        {"name": "interval", "type": "int", "default": 30, "min": 1, "label": "Interval between two runs (s)"},
        {"name": "NUOVO", "type": "int", "default": 10, "min": 1, "label": "Interval between two runs (s)"},
    ],
}

"""
2. The function called at every cycle
"""
def run(db, inp, params, instance_id):

    minutes = int(params["minutes"])
    since = datetime.datetime.now() - datetime.timedelta(minutes=minutes)
    measures = list(
        db[inp["collection"]]
        .find({"dr_id": inp["dr_id"], inp["parameter"]: {"$type": "number"}, "orario_invio": {"$gte": since}})
        .sort("orario_invio", 1)
    )
    if len(measures) < 2:
        return None  # not enough data yet

    first, last = measures[0], measures[-1]
    elapsed_min = (last["orario_invio"] - first["orario_invio"]).total_seconds() / 60
    if elapsed_min == 0:
        return None
    change = float(last[inp["parameter"]]) - float(first[inp["parameter"]])
    return {
        "rate_per_minute": round(change / elapsed_min, 4),
        "change": round(change, 4),
        "samples": len(measures),
        "minutes": minutes,
    }
