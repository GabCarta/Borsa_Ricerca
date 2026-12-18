"""
API della factory. Tutte richiedono l'header "Authorization: Bearer <token>" con il token
rilasciato da Authentication al login: l'utente (e quindi il namespace) viene dal token,
non dal corpo della richiesta.
"""

import datetime
import os
import re
import uuid
from functools import wraps

from flask import g, jsonify, request
from pymongo import MongoClient

from auth_token import read_token
from k3s_dt import (
    CONFIG_DIR,
    container_logs,
    delete_digital_twin,
    delete_namespace,
    dt_state,
    ensure_namespace,
    errore_k8s,
    indirizzo_interno,
    namespace_utente,
    nome_k8s,
    porta_dr,
    porta_servizio,
    scale_digital_twin,
    servizio_api,
    set_dt_pubblico,
    spawn_digital_twin,
)
from kubernetes.client.exceptions import ApiException
from service_catalog import check_params, full_catalog

# indirizzo a cui sono raggiungibili le NodePort dei DT (IP della VM con K3s)
DT_PUBLIC_HOST = os.environ.get("DT_PUBLIC_HOST", "localhost")
TIPI_NUMERICI = ("float", "int")
PROTOCOLLI = ("http", "mqtt")


# Funzione usata per instaurare la connessione con il database della piattaforma
def get_client():
    env_url = os.environ.get("DATABASE_URL")
    if not env_url:
        raise ValueError("Not found DATABASE_URL environment variable")
    return MongoClient(env_url)


def get_dt_db():
    return get_client()["Digital_Twin"]


def get_dr_db():
    return get_client()["Digital_Replica"]


# ---------------- autenticazione ----------------


def login_required(funzione):
    @wraps(funzione)
    def controllata(*args, **kwargs):
        intestazione = request.headers.get("Authorization", "")
        utente = read_token(intestazione[7:]) if intestazione.startswith("Bearer ") else None
        if not utente:
            return jsonify({"error": "Missing or invalid token: log in again"}), 401
        g.utente = utente
        return funzione(*args, **kwargs)

    return controllata


def admin_required(funzione):
    @wraps(funzione)
    @login_required
    def controllata(*args, **kwargs):
        if g.utente.get("role") != "admin":
            return jsonify({"error": "Only the admin can do this"}), 403
        return funzione(*args, **kwargs)

    return controllata


def is_admin():
    return g.utente.get("role") == "admin"


# il DT, solo se e' dell'utente del token (l'admin li vede tutti)
def find_dt(dt_id):
    filtro = {"dt_id": dt_id}
    if not is_admin():
        filtro["owner_id"] = g.utente["user_id"]
    return get_dt_db().DT.find_one(filtro)


def pubblico(dt):
    # record da restituire alla dashboard
    dt = dict(dt)
    if "_id" in dt:
        dt["_id"] = str(dt["_id"])
    dt.pop("dt_token", None)  # campo dei DT creati con la versione precedente
    return dt


def parametri_esposti(dr):
    # parametri di una DR di un DT pubblico che gli altri utenti possono usare come input
    return [p for p, tipo in (dr.get("parameters") or {}).items() if tipo in TIPI_NUMERICI]


def nome_input(inp, nomi_dr):
    if inp.get("source") == "public":
        return f"{inp.get('dt_name')}/{inp.get('dr_name')}.{inp['parameter']} ({inp.get('protocol', 'http').upper()})"
    return f"{nomi_dr.get(inp['dr_id'], inp['dr_id'])}.{inp['parameter']}"


# DR con un broker MQTT nel profilo (servono per gli input MQTT dai DT pubblici)
def dr_con_mqtt(ids):
    if not ids:
        return set()
    return {
        p["id"]
        for p in get_dr_db().registered_devices.find({"id": {"$in": list(ids)}}, {"_id": 0, "id": 1, "mqtt": 1})
        if (p.get("mqtt") or {}).get("broker_address")
    }


# vista di un DT pubblico per gli altri utenti: descrizione, DR con i parametri esposti e servizi,
# senza indirizzi, namespace, pod, email del proprietario e token.
# dr_id serve a chi sceglie un parametro come input di un suo servizio (Create DT, sorgente "Public DT")
def vista_pubblica(dt, con_mqtt=frozenset()):
    nomi_dr = {d["dr_id"]: d.get("dr_name") for d in dt.get("drs", [])}
    return {
        "dt_id": dt["dt_id"],
        "dt_name": dt.get("dt_name"),
        "description": dt.get("description", ""),
        "category": dt.get("category"),
        "location": dt.get("location", ""),
        "owner_name": dt.get("owner_name"),
        "created_at": dt.get("created_at"),
        "status": dt.get("status"),
        "mine": dt.get("owner_id") == g.utente["user_id"],
        "drs": [
            {
                "dr_id": d["dr_id"],
                "dr_name": d.get("dr_name"),
                "parameters": d.get("parameters", {}),
                "exposed": parametri_esposti(d),
                "mqtt": d["dr_id"] in con_mqtt,
            }
            for d in dt.get("drs", [])
        ],
        "exposed_parameters": sum(len(parametri_esposti(d)) for d in dt.get("drs", [])),
        "services": [
            {
                "name": s.get("name"),
                "service_id": s.get("service_id"),
                "params": s.get("params", {}),
                "inputs": [nome_input(i, nomi_dr) for i in s.get("inputs", [])],
            }
            for s in dt.get("services", [])
        ],
    }


def stato_live(dt):
    try:
        return dt_state(dt["namespace"], dt["pod_name"])
    except Exception:
        return "unknown"


# ---------------- creazione ----------------


def prepara_drs(richieste, email):
    # profili delle DR dal db della piattaforma: la factory li passa al pod alla creazione,
    # poi il DT non legge piu' niente da qui
    # lista vuota: DT con soli servizi che non leggono dati dalle DR (es. External ping)
    ids = [d["dr_id"] if isinstance(d, dict) else d for d in richieste]
    if not ids:
        return [], None
    if len(set(ids)) != len(ids):
        return None, "The same Digital Replica is selected twice"
    profili = {
        p["id"]: p
        for p in get_dr_db().registered_devices.find(
            {"id": {"$in": ids}, "owner": email}, {"_id": 0}
        )
    }
    drs = []
    for i, dr_id in enumerate(ids):
        p = profili.get(dr_id)
        if not p:
            return None, f"Digital Replica {dr_id} not found among yours"
        drs.append(
            {
                "dr_id": dr_id,
                "dr_name": p.get("name"),
                "collection": p.get("collection"),
                "parameters": p.get("parameters", {}),
                "port": porta_dr(i),
                "security_key": p.get("security_key", ""),
                "profile": {k: v for k, v in p.items() if k != "security_key"},
            }
        )
    return drs, None


def input_pubblico(inp, nome, instance_id):
    """
    Input preso da una DR di un DT pubblico (anche di un altro utente).
    Il servizio non legge il db dell'altro DT: con "http" chiama l'API getData della DR
    (indirizzo interno del cluster), con "mqtt" si iscrive al broker della DR.
    I dati letti li copia nel db del proprio DT, nella collection indicata qui,
    cosi' le funzioni dei servizi lavorano come con le DR del DT.
    Restituisce (input, DT pubblico, errore).
    """
    par = inp.get("parameter")
    protocollo = (inp.get("protocol") or "http").lower()
    if protocollo not in PROTOCOLLI:
        return None, None, f"'{nome}': protocol must be HTTP or MQTT"
    dt = get_dt_db().DT.find_one({"dt_id": inp.get("dt_id"), "visibility": "public"})
    if not dt:
        return None, None, f"'{nome}': public Digital Twin {inp.get('dt_id')} not found (or no longer public)"
    dr = next((d for d in dt.get("drs", []) if d["dr_id"] == inp.get("dr_id")), None)
    if not dr:
        return None, None, f"'{nome}': DR {inp.get('dr_id')} is not in the public DT '{dt.get('dt_name')}'"
    if par not in parametri_esposti(dr):
        return None, None, f"'{nome}': {par} is not a numeric parameter of {dr.get('dr_name')}"

    nuovo = {
        "source": "public",
        "dt_id": dt["dt_id"],
        "dt_name": dt.get("dt_name"),
        "owner_name": dt.get("owner_name"),
        "dr_id": dr["dr_id"],
        "dr_name": dr.get("dr_name"),
        "parameter": par,
        "protocol": protocollo,
        # collection nel db del proprio DT in cui il servizio copia i dati letti
        "collection": f"public_{instance_id.replace('-', '_')}",
    }
    if protocollo == "http":
        nuovo["url"] = indirizzo_interno(dt["namespace"], dt["pod_name"], dr["port"])
    else:
        profilo = get_dr_db().registered_devices.find_one({"id": dr["dr_id"]}, {"_id": 0, "mqtt": 1}) or {}
        mqtt = profilo.get("mqtt") or {}
        if not mqtt.get("broker_address") or not mqtt.get("topic_subscribe"):
            return None, None, f"'{nome}': {dr.get('dr_name')} has no MQTT broker, choose HTTP"
        nuovo["mqtt"] = {
            "broker_address": mqtt["broker_address"],
            "port": int(mqtt.get("port") or 1883),
            # setData della DR pubblica su <topic_subscribe>/<id>: mi iscrivo a tutto il ramo
            "topic": f"{mqtt['topic_subscribe']}/#",
        }
    return nuovo, dt, None


def prepara_servizi(richieste, drs):
    per_id = {d["dr_id"]: d for d in drs}
    dt_pubblici = {}  # DT pubblici usati come sorgente: la factory apre loro la NetworkPolicy
    # con il codice: i servizi degli utenti lo portano nella ConfigMap del DT
    catalogo = full_catalog(with_code=True) if richieste else {}
    servizi = []
    for i, s in enumerate(richieste):
        service_id = s.get("service_id")
        voce = catalogo.get(service_id)
        params, errore = check_params(service_id, s.get("params"), voce)
        if errore:
            return None, f"Service {i + 1}: {errore}"
        nome = (s.get("name") or voce["name"]).strip()

        # id unico nel DT: nome del container, configurazione e risultati
        instance_id = f"svc-{i + 1}"

        inputs = []
        for inp in s.get("inputs") or []:
            if inp.get("source") == "public":
                if voce.get("parameters") and inp.get("parameter") not in voce["parameters"]:
                    return None, f"'{nome}' works only on: {', '.join(voce['parameters'])}"
                nuovo, dt_pub, errore = input_pubblico(inp, nome, instance_id)
                if errore:
                    return None, errore
                # stessa DR con due protocolli: le misure arriverebbero due volte
                if any(x.get("source") == "public" and x["dr_id"] == nuovo["dr_id"]
                       and x["protocol"] != nuovo["protocol"] for x in inputs):
                    return None, f"'{nome}': use one protocol for {nuovo['dr_name']} ({nuovo['dt_name']})"
                if nuovo["protocol"] == "http":
                    dt_pubblici[dt_pub["dt_id"]] = dt_pub
                inputs.append(nuovo)
                continue
            dr = per_id.get(inp.get("dr_id"))
            par = inp.get("parameter")
            if not dr:
                return None, f"'{nome}': input DR {inp.get('dr_id')} is not in this Digital Twin"
            if dr["parameters"].get(par) not in TIPI_NUMERICI:
                return None, f"'{nome}': {par} is not a numeric parameter of {dr['dr_name']}"
            # servizio che lavora solo su certi parametri (SERVICE["parameters"] del suo autore)
            if voce.get("parameters") and par not in voce["parameters"]:
                return None, f"'{nome}' works only on: {', '.join(voce['parameters'])}"
            inputs.append({"dr_id": dr["dr_id"], "parameter": par, "collection": dr["collection"]})
        if len(inputs) < voce["min_inputs"]:
            return None, f"'{nome}': choose at least {voce['min_inputs']} input (from your DRs or from a public DT)"
        intervallo = params.pop("interval")
        config = {
            "instance_id": instance_id,
            "service_id": service_id,
            "name": nome,
            "interval": intervallo,
            "params": params,
            "inputs": inputs,
        }
        servizio = {
            "instance_id": instance_id,
            "service_id": service_id,
            "name": nome,
            "inputs": inputs,
            "params": params,
            "interval": intervallo,
            "port": porta_servizio(i),
            "config": config,
        }
        if not voce.get("builtin"):
            # servizio di un utente: il codice approvato va nella ConfigMap accanto alla
            # configurazione e main.py lo carica da li'. Il DT tiene la versione approvata
            # anche se l'admin poi modifica o disattiva il servizio nel catalogo.
            servizio["code"] = voce["code"]
            servizio["version"] = voce.get("approved_at")
            config["code_file"] = f"{CONFIG_DIR}/{instance_id}.py"
        servizi.append(servizio)

    # le DR dei DT pubblici letti via HTTP devono accettare richieste dagli altri namespace
    # (la NetworkPolicy dt-isolation le blocca). Vale anche per i DT pubblici creati prima.
    for dt in dt_pubblici.values():
        try:
            set_dt_pubblico(dt["namespace"], dt["pod_name"], [d["port"] for d in dt.get("drs", [])], True)
        except ApiException as e:
            return None, f"Public DT '{dt.get('dt_name')}': {errore_k8s(e)}"
    return servizi, None


@login_required
def create_dt():
    data = request.get_json(silent=True)
    if not data or not (data.get("dt_name") or "").strip():
        return jsonify({"error": "Missing Digital Twin name"}), 400
    # un DT puo' avere solo DR, solo servizi o entrambi, ma non essere vuoto
    if not data.get("drs") and not data.get("services"):
        return jsonify({"error": "Choose at least one DR or one service"}), 400
    if data.get("visibility", "private") not in ("private", "public"):
        return jsonify({"error": "visibility must be private or public"}), 400

    utente = g.utente
    try:
        drs, errore = prepara_drs(data.get("drs") or [], utente["email"])
        if not errore:
            services, errore = prepara_servizi(data.get("services") or [], drs)
    except Exception as e:
        return jsonify({"error": f"Platform database error: {e}"}), 500
    if errore:
        return jsonify({"error": errore}), 400

    dt_id = uuid.uuid4().hex[:8]
    pod_name = f"dt-{nome_k8s(data['dt_name'])}-{dt_id}"

    try:
        namespace = ensure_namespace(utente["user_id"], utente["email"])
    except ApiException as e:
        return jsonify({"error": errore_k8s(e)}), 500
    except Exception as e:
        return jsonify({"error": f"K3s error: {e}"}), 500

    # crea il pod del DT su K3s (se fallisce a meta', spawn cancella quello che ha creato)
    ok, messaggio = spawn_digital_twin(namespace, pod_name, drs, services)
    if not ok:
        return jsonify({"error": messaggio}), 500

    dt = {
        "dt_id": dt_id,
        "dt_name": data["dt_name"].strip(),
        "description": (data.get("description") or "").strip(),
        "category": data.get("category"),
        "location": (data.get("location") or "").strip(),
        "visibility": data.get("visibility", "private"),
        "owner_id": utente["user_id"],
        "owner_email": utente["email"],
        "owner_name": utente.get("name"),
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": "running",
        "namespace": namespace,
        "pod_name": pod_name,
        "address": DT_PUBLIC_HOST,
        "drs": [
            {
                "dr_id": d["dr_id"],
                "dr_name": d["dr_name"],
                "collection": d["collection"],
                "parameters": d["parameters"],
                "port": d["port"],
                "node_port": d["node_port"],
                "url": f"http://{DT_PUBLIC_HOST}:{d['node_port']}",
            }
            for d in drs
        ],
        # i servizi non hanno un indirizzo pubblico: la factory li chiama tramite K3s
        "services": [
            {k: s[k] for k in ("instance_id", "service_id", "name", "inputs", "params", "interval", "port", "version")
             if k in s}
            for s in services
        ],
    }

    #  salva il DT nel db Digital_Twin; se non riesce il DT su K3s non deve restare orfano
    try:
        if dt["visibility"] == "public" and drs:
            # le sue DR si possono leggere dai servizi dei DT degli altri utenti
            set_dt_pubblico(namespace, pod_name, [d["port"] for d in drs], True)
        get_dt_db().DT.insert_one(dict(dt))
    except Exception as e:
        delete_digital_twin(namespace, pod_name)
        return jsonify({"error": f"DT not saved, removed from K3s: {e}"}), 500
    return jsonify({"message": messaggio, "dt": pubblico(dt)}), 201


# ---------------- lettura ----------------


# DT dell'utente del token (l'admin con ?all=1 li vede tutti)
@login_required
def get_user_dts():
    filtro = {} if (is_admin() and request.args.get("all")) else {"owner_id": g.utente["user_id"]}
    try:
        dts = []
        for doc in get_dt_db().DT.find(filtro):
            doc = pubblico(doc)
            if request.args.get("state"):
                doc["state"] = stato_live(doc)
            dts.append(doc)
        return jsonify({"dts": dts}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@login_required
def get_dt(dt_id):
    dt = find_dt(dt_id)
    if not dt:
        return jsonify({"error": "Digital Twin not found"}), 404
    dt = pubblico(dt)
    dt["state"] = stato_live(dt)
    return jsonify({"dt": dt}), 200


# DT pubblici di tutti gli utenti (quelli privati li vede solo il proprietario).
# Filtri facoltativi: ?category=Home  ?q=testo nel nome/descrizione
@login_required
def get_public_dts():
    filtro = {"visibility": "public"}
    if request.args.get("category"):
        filtro["category"] = request.args["category"]
    if request.args.get("q"):
        testo = {"$regex": re.escape(request.args["q"]), "$options": "i"}
        filtro["$or"] = [{"dt_name": testo}, {"description": testo}]
    try:
        trovati = list(get_dt_db().DT.find(filtro).sort("created_at", -1))
        con_mqtt = dr_con_mqtt({d["dr_id"] for dt in trovati for d in dt.get("drs", [])})
        dts = [vista_pubblica(d, con_mqtt) for d in trovati]
        return jsonify({"dts": dts}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@login_required
def get_public_dt(dt_id):
    dt = get_dt_db().DT.find_one({"dt_id": dt_id, "visibility": "public"})
    if not dt:
        return jsonify({"error": "Digital Twin not found"}), 404
    con_mqtt = dr_con_mqtt({d["dr_id"] for d in dt.get("drs", [])})
    return jsonify({"dt": vista_pubblica(dt, con_mqtt)}), 200


# ---------------- gestione ----------------


# il proprietario rende il DT pubblico o privato
@login_required
def set_visibility(dt_id):
    data = request.get_json(silent=True) or {}
    visibilita = data.get("visibility")
    if visibilita not in ("private", "public"):
        return jsonify({"error": "visibility must be private or public"}), 400
    dt = find_dt(dt_id)
    if not dt:
        return jsonify({"error": "Digital Twin not found"}), 404
    # pubblico: le DR accettano le richieste dei servizi degli altri utenti; privato: non piu'
    # (i servizi degli altri che le leggevano via HTTP smettono di ricevere dati)
    if dt.get("drs"):
        try:
            set_dt_pubblico(dt["namespace"], dt["pod_name"], [d["port"] for d in dt["drs"]],
                            visibilita == "public")
        except ApiException as e:
            return jsonify({"error": errore_k8s(e)}), 500
    get_dt_db().DT.update_one({"dt_id": dt_id}, {"$set": {"visibility": visibilita}})
    return jsonify({"message": f"Digital Twin is now {visibilita}", "visibility": visibilita}), 200


def _scala(dt_id, repliche, stato):
    dt = find_dt(dt_id)
    if not dt:
        return jsonify({"error": "Digital Twin not found"}), 404
    try:
        scale_digital_twin(dt["namespace"], dt["pod_name"], repliche)
    except ApiException as e:
        return jsonify({"error": errore_k8s(e)}), 500
    get_dt_db().DT.update_one({"dt_id": dt_id}, {"$set": {"status": stato}})
    return jsonify({"message": f"Digital Twin {stato}", "status": stato}), 200


@login_required
def start_dt(dt_id):
    return _scala(dt_id, 1, "running")


@login_required
def stop_dt(dt_id):
    return _scala(dt_id, 0, "stopped")


@login_required
def delete_dt(dt_id):
    dt = find_dt(dt_id)
    if not dt:
        return jsonify({"error": "Digital Twin not found"}), 404
    try:
        delete_digital_twin(dt["namespace"], dt["pod_name"])
    except ApiException as e:
        return jsonify({"error": errore_k8s(e)}), 500
    get_dt_db().DT.delete_one({"dt_id": dt_id})
    return jsonify({"message": "Digital Twin deleted"}), 200


# ---------------- servizi del DT ----------------

AZIONI_GET = ("status", "output", "logs")
AZIONI_POST = ("start", "stop")


# la dashboard non conosce il token del DT: passa dalla factory, che chiama l'API del servizio
@login_required
def service_api(dt_id, instance_id, action):
    dt = find_dt(dt_id)
    if not dt:
        return jsonify({"error": "Digital Twin not found"}), 404
    srv = next((s for s in dt.get("services", []) if s["instance_id"] == instance_id), None)
    if not srv:
        return jsonify({"error": "Service not found in this Digital Twin"}), 404
    if (request.method == "GET") != (action in AZIONI_GET) or action not in AZIONI_GET + AZIONI_POST:
        return jsonify({"error": "Unknown action"}), 404

    # il servizio non ha porte aperte fuori dal cluster: lo chiamo tramite l'API di K3s
    try:
        codice, corpo = servizio_api(
            dt["namespace"], dt["pod_name"], srv["port"], request.method, action, request.args.to_dict()
        )
        motivo = None if codice < 500 else f"HTTP {codice}"
    except Exception as e:
        codice, corpo, motivo = 502, b"", str(e)

    if motivo is None:
        return (corpo, codice, {"Content-Type": "application/json"})
    # servizio non raggiungibile (DT fermo o container in crash): i log li prendo da K3s
    if action == "logs":
        try:
            testo = container_logs(dt["namespace"], dt["pod_name"], instance_id,
                                   request.args.get("lines", default=100, type=int))
            return jsonify({"logs": testo.splitlines(), "source": "k3s"}), 200
        except Exception:
            pass
    return jsonify({"error": f"Service not reachable: {motivo}"}), 502


# ---------------- namespace utente (admin) ----------------


# da chiamare quando l'admin approva un utente (altrimenti si crea al suo primo DT)
@admin_required
def create_user_namespace():
    data = request.get_json(silent=True) or {}
    if not data.get("user_id"):
        return jsonify({"error": "user_id missing"}), 400
    try:
        ns = ensure_namespace(data["user_id"], data.get("email", ""))
    except ApiException as e:
        return jsonify({"error": errore_k8s(e)}), 500
    return jsonify({"namespace": ns}), 201


# da chiamare quando un utente viene eliminato: cancella il namespace con tutti i suoi DT
@admin_required
def delete_user_namespace(user_id):
    try:
        delete_namespace(user_id)
    except ApiException as e:
        return jsonify({"error": errore_k8s(e)}), 500
    get_dt_db().DT.delete_many({"owner_id": user_id})
    return jsonify({"message": f"Namespace {namespace_utente(user_id)} deleted"}), 200
