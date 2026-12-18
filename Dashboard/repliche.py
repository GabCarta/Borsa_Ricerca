"""
Funzioni sulle Digital Replica usate da piu' pagine:
registrazione di una DR (New Digital Replica e copia in Create DT) e DT in cui e' usata ogni DR.
"""

import uuid

import requests

from indirizzi import DR_REG_URL

MQTT_BROKER = "broker.mqttdashboard.com"
MQTT_PORT = 1883


def nome_pulito(nome):
    """Nome della collection e del topic ricavato dal nome della DR"""
    return nome.strip().replace(" ", "_")


def registra_dr(nome, descrizione, parametri, email):
    """
    Registra una nuova DR su dr-registration.
    parametri: {nome_parametro: tipo}, es. {"temperature": "float"}
    Restituisce (dr_id, chiave, errore): se errore non e' None la DR non e' stata creata.
    """
    dr_id = f"dr_{uuid.uuid4().hex[:8]}"  # id unico della DR
    col_name = nome_pulito(nome)
    payload = {
        "Profile": {
            "id": dr_id,
            "name": nome.strip(),
            "description": (descrizione or "").strip(),
            "owner": email,
        },
        "collections": {
            col_name: {
                "db_collection_name": col_name,
                "required_fields": {"id": "string"},
                "allowed_id": [col_name],
                "allowed_values": dict(parametri),
            }
        },
        "brokers": {
            "mqtt": {
                "broker_address": MQTT_BROKER,
                "port": MQTT_PORT,
                "topic_subscribe": f"topic_{col_name}",
            }
        },
        "database": {"host": "mio-mongo", "port": 27017, "db_name": "Digital_Replica"},
    }
    try:
        risposta = requests.post(f"{DR_REG_URL}/api/registration", json=payload, timeout=15)
    except Exception as e:
        return None, None, f"Error connecting to the registration server: {e}"
    if risposta.status_code == 200:
        return dr_id, risposta.json().get("key"), None
    if risposta.status_code == 409:
        return None, None, f"A Digital Replica called '{nome.strip()}' already exists."
    return None, None, f"Registration failed ({risposta.status_code})"


def nome_copia(nome, nomi_esistenti):
    """Primo nome libero per la copia: conditioner -> conditioner_copy, conditioner_copy2, ..."""
    usati = {n.lower() for n in nomi_esistenti if n}
    base = f"{nome_pulito(nome)}_copy"
    candidato, n = base, 2
    while candidato.lower() in usati:
        candidato, n = f"{base}{n}", n + 1
    return candidato


def copia_dr(dr, nomi_esistenti, email):
    """Crea una copia della DR (stessi parametri, nuovo id, nuova chiave e nuova collection)
    da mettere in un altro DT. Restituisce (dr_copia, errore)."""
    nome = nome_copia(dr.get("name") or dr.get("collezione") or "dr", nomi_esistenti)
    descrizione = dr.get("description") or f"Copy of {dr.get('name')} ({dr.get('device_id')})"
    dr_id, chiave, errore = registra_dr(nome, descrizione, dr.get("parameters") or {}, email)
    if errore:
        return None, errore
    copia = dict(dr, device_id=dr_id, name=nome, collezione=nome, key=chiave)
    return copia, None


def dt_per_dr(dts):
    """{dr_id: [nomi dei DT che usano quella DR]}"""
    usate = {}
    for dt in dts:
        for dr in dt.get("drs", []):
            usate.setdefault(dr.get("dr_id"), []).append(dt.get("dt_name"))
    return usate
