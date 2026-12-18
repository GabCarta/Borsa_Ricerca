"""
Creazione della figura Admin per la gestione della piattaforma
"""

from flask import Flask, request, jsonify
from pymongo import MongoClient
from bson import ObjectId
import os
import re

from management_user import get_db, get_dt_db, login

app = Flask(__name__)


# connection into db of DR
def get_dr_db():
    client = MongoClient(os.environ.get("DATABASE_URL"))
    return client["Digital_Replica"]


# nome esatto ma non care sensitive
def same_name(name):
    return {"$regex": f"^{re.escape(name)}$", "$options": "i"}


# funzione usata per contare il numero di richieste da parte dell'utente
@app.route("/count_request", methods=["GET"])
def statistic():
    email = request.args.get("email")
    if not email:
        return jsonify({"error": "email missing"}), 400
    if not is_admin_email(email):
        return jsonify({"error": "Only the admin can see the statistic"}), 403
    try:
        db = get_db()
        users = db.User.count_documents({})
        digital_twins = get_dt_db().DT.count_documents({})
        registrations = db.User.count_documents({"status": "pending"})
        parameters = db.RequestedParameters.count_documents({"status": "pending"})
        services = db.Services.count_documents({"status": "pending"})

        return (
            jsonify(
                {
                    "users": users,
                    "digital_twins": digital_twins,
                    "pending": {
                        "registrations": registrations,
                        "parameters": parameters,
                        "services": services,
                        "total": registrations + parameters + services,
                    },
                }
            ),
            200,
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ricezione della lista dei parametri usati per la creazione delle DR, salvati poi nel Db
@app.route("/upload_parameters", methods=["POST"])
def upload_parameters():
    data = request.get_json()
    if not data or not data.get("parameters"):
        return jsonify({"error": "No parameters provided"}), 400
    try:
        dr_db = get_dr_db()
        for name, info in data["parameters"].items():
            #  se c'è già un parametro con questo nome non fa niente, altrimenti lo crea
            dr_db.Parameters.update_one(
                {"name": name},
                {
                    "$setOnInsert": {
                        "name": name,
                        "type": info.get("type"),
                        "unit": info.get("unit"),
                    }
                },
                upsert=True,
            )
        return jsonify({"message": "Parameters loaded"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Funzione per mettere a disposisizione i parametri salvati nel db.
@app.route("/parameters", methods=["GET"])
def get_parameters():
    try:
        dr_db = get_dr_db()
        parameters = {}
        for doc in dr_db.Parameters.find({}):
            parameters[doc["name"]] = {"type": doc["type"], "unit": doc.get("unit")}
        return jsonify({"parameters": parameters}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# lista delle richieste per nuovi parametri
@app.route("/parameter_requests", methods=["GET"])
def get_parameter_requests():
    email = request.args.get("email")
    if not email:
        return jsonify({"error": "email missing"}), 400
    if not is_admin_email(email):
        return jsonify({"error": "Only the admin can see the requests"}), 403
    try:
        db = get_db()
        requests_list = []
        for doc in db.RequestedParameters.find({"status": "pending"}):
            doc["_id"] = str(doc["_id"])  # ObjectId non si può mettere nel JSON
            requests_list.append(doc)
        return jsonify({"requests": requests_list}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# funzione per accettare o declinare le richieste di nuovi parametri
@app.route("/review_parameter_request", methods=["POST"])
def review_parameter_request():
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400
    if not is_admin_email(data.get("email")):
        return jsonify({"error": "Only the admin can review requests"}), 403
    decision = data.get("decision")
    if decision not in ["accepted", "rejected"]:
        return jsonify({"error": "decision must be accepted or rejected"}), 400
    try:
        db = get_db()
        dr_db = get_dr_db()
        parameter = db.RequestedParameters.find_one({"_id": ObjectId(data.get("id"))})
        if not parameter:
            return jsonify({"error": "Request not found"}), 404
        if parameter["status"] != "pending":
            return jsonify({"error": "Request already " + parameter["status"]}), 409

        # salva parametri
        if decision == "accepted":
            if dr_db.Parameters.find_one({"name": same_name(parameter["name"])}):
                return jsonify({"error": "Parameter already in the list"}), 409
            dr_db.Parameters.insert_one(
                {
                    "name": parameter["name"],
                    "type": parameter["type"],
                    "unit": parameter.get("unit"),
                }
            )

        db.RequestedParameters.update_one(
            {"_id": parameter["_id"]}, {"$set": {"status": decision}}
        )
        return jsonify({"message": "Request " + decision}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ---------------- pagine admin: Users e DR parameters ----------------

STATI_UTENTE = ("active", "pending", "rejected", "suspended")
RUOLI = ("user", "admin")


# admin = quello del .env (ADMIN_EMAIL) oppure un utente attivo promosso con "Make admin"
def is_admin_email(email):
    if not email:
        return False
    if email == os.environ.get("ADMIN_EMAIL"):
        return True
    return get_db().User.find_one({"email": email, "role": "admin", "status": {"$in": ["active", None]}}) is not None


# email dell'admin: nella query (GET/DELETE) oppure nel JSON (POST/PUT)
def admin_email():
    data = request.get_json(silent=True) or {}
    return request.args.get("email") or data.get("email")


# lista degli utenti, senza password; status mancante = utente registrato prima dell'approvazione
@app.route("/admin/users", methods=["GET"])
def admin_users():
    if not is_admin_email(admin_email()):
        return jsonify({"error": "Only the admin can see the users"}), 403
    try:
        db = get_db()
        dr_db = get_dr_db()
        utenti = []
        for doc in db.User.find({}, {"password": 0}).sort("_id", -1):
            utenti.append(
                {
                    "user_id": str(doc["_id"]),
                    "name": doc.get("name"),
                    "email": doc.get("email"),
                    "organization": doc.get("organization"),
                    "reason": doc.get("reason_to_access"),
                    "status": doc.get("status", "active"),
                    "role": doc.get("role", "user"),
                    "created_at": doc["_id"].generation_time.strftime("%Y-%m-%d %H:%M"),
                    "replicas": dr_db.registered_devices.count_documents({"owner": doc.get("email")}),
                }
            )
        return jsonify({"users": utenti}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# l'admin cambia lo stato di un utente: active (approvato), rejected, suspended
@app.route("/admin/review_user", methods=["POST"])
def admin_review_user():
    data = request.get_json(silent=True) or {}
    if not is_admin_email(data.get("email")):
        return jsonify({"error": "Only the admin can review users"}), 403
    stato = data.get("status")
    if stato not in STATI_UTENTE:
        return jsonify({"error": "status must be one of " + ", ".join(STATI_UTENTE)}), 400
    try:
        risultato = get_db().User.update_one(
            {"_id": ObjectId(data.get("user_id"))}, {"$set": {"status": stato}}
        )
        if risultato.matched_count == 0:
            return jsonify({"error": "User not found"}), 404
        return jsonify({"message": f"User {stato}"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# l'admin rende admin un utente (role "admin") o lo riporta utente normale (role "user").
# Il nuovo ruolo vale dal prossimo login dell'utente.
@app.route("/admin/set_role", methods=["POST"])
def admin_set_role():
    data = request.get_json(silent=True) or {}
    if not is_admin_email(data.get("email")):
        return jsonify({"error": "Only the admin can change roles"}), 403
    ruolo = data.get("role")
    if ruolo not in RUOLI:
        return jsonify({"error": "role must be one of " + ", ".join(RUOLI)}), 400
    try:
        db = get_db()
        utente = db.User.find_one({"_id": ObjectId(data.get("user_id"))})
        if not utente:
            return jsonify({"error": "User not found"}), 404
        if utente.get("email") == data.get("email"):
            return jsonify({"error": "You can't change your own role"}), 400
        if ruolo == "admin" and utente.get("status", "active") != "active":
            return jsonify({"error": "Only an active user can become admin"}), 400
        db.User.update_one({"_id": utente["_id"]}, {"$set": {"role": ruolo}})
        nome = utente.get("name") or utente.get("email")
        return jsonify({"message": f"{nome} is now {'an admin' if ruolo == 'admin' else 'a normal user'}"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# cancella l'utente; namespace e DT li cancella la factory (DELETE /api/namespace/<user_id>)
@app.route("/admin/users/<user_id>", methods=["DELETE"])
def admin_delete_user(user_id):
    if not is_admin_email(admin_email()):
        return jsonify({"error": "Only the admin can delete users"}), 403
    try:
        risultato = get_db().User.delete_one({"_id": ObjectId(user_id)})
        if risultato.deleted_count == 0:
            return jsonify({"error": "User not found"}), 404
        return jsonify({"message": "User deleted"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# parametri con il numero di DR che li usano (un parametro usato non si cancella)
@app.route("/admin/parameters", methods=["GET"])
def admin_parameters():
    if not is_admin_email(admin_email()):
        return jsonify({"error": "Only the admin can manage the parameters"}), 403
    try:
        dr_db = get_dr_db()
        parametri = []
        for doc in dr_db.Parameters.find({}).sort("name", 1):
            parametri.append(
                {
                    "name": doc["name"],
                    "type": doc.get("type"),
                    "unit": doc.get("unit"),
                    "used_by": dr_db.registered_devices.count_documents(
                        {f"parameters.{doc['name']}": {"$exists": True}}
                    ),
                }
            )
        return jsonify({"parameters": parametri}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


TIPI_PARAMETRO = ("float", "int", "string")


@app.route("/admin/parameters", methods=["POST"])
def admin_add_parameter():
    data = request.get_json(silent=True) or {}
    if not is_admin_email(data.get("email")):
        return jsonify({"error": "Only the admin can manage the parameters"}), 403
    nome = (data.get("name") or "").strip()
    if not nome:
        return jsonify({"error": "name missing"}), 400
    if data.get("type") not in TIPI_PARAMETRO:
        return jsonify({"error": "type must be float, int or string"}), 400
    try:
        dr_db = get_dr_db()
        if dr_db.Parameters.find_one({"name": same_name(nome)}):
            return jsonify({"error": "Parameter already in the list"}), 409
        dr_db.Parameters.insert_one(
            {"name": nome, "type": data["type"], "unit": (data.get("unit") or "").strip()}
        )
        return jsonify({"message": f"Parameter {nome} added"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# si cambia sempre l'unita'; il tipo solo se nessuna DR usa il parametro
@app.route("/admin/parameters/<name>", methods=["PUT"])
def admin_edit_parameter(name):
    data = request.get_json(silent=True) or {}
    if not is_admin_email(data.get("email")):
        return jsonify({"error": "Only the admin can manage the parameters"}), 403
    try:
        dr_db = get_dr_db()
        parametro = dr_db.Parameters.find_one({"name": name})
        if not parametro:
            return jsonify({"error": "Parameter not found"}), 404
        modifiche = {"unit": (data.get("unit") or "").strip()}
        tipo = data.get("type")
        if tipo and tipo != parametro.get("type"):
            if tipo not in TIPI_PARAMETRO:
                return jsonify({"error": "type must be float, int or string"}), 400
            if dr_db.registered_devices.count_documents({f"parameters.{name}": {"$exists": True}}):
                return jsonify({"error": "The type can't change: some Digital Replicas use this parameter"}), 409
            modifiche["type"] = tipo
        dr_db.Parameters.update_one({"name": name}, {"$set": modifiche})
        return jsonify({"message": f"Parameter {name} updated"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/admin/parameters/<name>", methods=["DELETE"])
def admin_delete_parameter(name):
    if not is_admin_email(admin_email()):
        return jsonify({"error": "Only the admin can manage the parameters"}), 403
    try:
        dr_db = get_dr_db()
        if dr_db.registered_devices.count_documents({f"parameters.{name}": {"$exists": True}}):
            return jsonify({"error": "Some Digital Replicas use this parameter: it can't be deleted"}), 409
        risultato = dr_db.Parameters.delete_one({"name": name})
        if risultato.deleted_count == 0:
            return jsonify({"error": "Parameter not found"}), 404
        return jsonify({"message": f"Parameter {name} deleted"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
