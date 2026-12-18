"""
Input presi dalle DR dei DT pubblici (anche di altri utenti).

Il servizio non puo' leggere il db di un altro DT, quindi per ogni DR pubblica usata come input:
- protocollo "http": ogni INTERVAL secondi chiama GET <url>/api/getData?sender_id=<dr_id>&mode=history
  (l'indirizzo interno del cluster lo mette la factory nella configurazione);
- protocollo "mqtt": si iscrive al broker della DR e riceve le misure che la DR pubblica con setData.

Le misure ricevute le copia nel db del proprio DT, nella collection dell'input
(public_<instance_id>), con gli stessi campi delle DR (dr_id, parametri, orario_invio).
Cosi' le funzioni dei servizi (default_service.py e quelle degli utenti) non cambiano:
leggono db[inp["collection"]] filtrando per dr_id come con le DR del proprio DT.
"""

import datetime
import email.utils
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# misure chieste alla DR a ogni lettura HTTP (le DR nuove rispettano "limit", le vecchie
# restituiscono tutta la storia: funziona lo stesso, ma la risposta e' piu' grande)
LIMITE_HTTP = 200


def leggi_orario(valore):
    # getData (Flask) restituisce le date come "Wed, 16 Dec 2026 11:35:00 GMT",
    # setData via MQTT come "2026-12-16 11:35:00.123456"
    if isinstance(valore, datetime.datetime):
        return valore
    if isinstance(valore, str):
        try:
            return email.utils.parsedate_to_datetime(valore).replace(tzinfo=None)
        except (TypeError, ValueError):
            pass
        try:
            return datetime.datetime.fromisoformat(valore).replace(tzinfo=None)
        except ValueError:
            pass
    return datetime.datetime.now()


def misura_locale(doc, dr_id, remote_id=None):
    misura = {k: v for k, v in doc.items() if k not in ("_id", "security_key", "sender_id")}
    misura["dr_id"] = dr_id
    misura["orario_invio"] = leggi_orario(doc.get("orario_invio"))
    if remote_id:
        misura["remote_id"] = remote_id
    return misura


class FontiPubbliche:
    def __init__(self, db, inputs, intervallo, log):
        self.db = db
        self.log = log
        self.intervallo = intervallo
        self.errori = {}  # ultimo errore per sorgente, letto da /api/status
        # una sorgente per DR e protocollo, anche se il servizio usa piu' parametri della stessa DR
        self.http = {}
        self.mqtt = {}
        for inp in inputs:
            if inp.get("source") != "public":
                continue
            chiave = (inp["dr_id"], inp["collection"])
            if inp.get("protocol") == "mqtt":
                self.mqtt.setdefault(chiave, inp)
            else:
                self.http.setdefault(chiave, inp)

    def presenti(self):
        return bool(self.http or self.mqtt)

    def avvia(self):
        for inp in self.mqtt.values():
            self._avvia_mqtt(inp)
        if self.http:
            threading.Thread(target=self._ciclo_http, daemon=True).start()
        if self.presenti():
            self.log(f"public inputs: {len(self.http)} via HTTP, {len(self.mqtt)} via MQTT")

    # ---------------- HTTP ----------------

    def _ciclo_http(self):
        while True:
            for inp in self.http.values():
                try:
                    nuove = self.leggi_http(inp)
                    self.errori.pop(inp["dr_id"], None)
                    if nuove:
                        self.log(f"{inp['dr_name']} ({inp['dt_name']}): {nuove} new readings via HTTP")
                except Exception as e:
                    if self.errori.get(inp["dr_id"]) != str(e):
                        self.log(f"public DR {inp['dr_name']} ({inp['dt_name']}) via HTTP: {e}")
                    self.errori[inp["dr_id"]] = str(e)
            time.sleep(self.intervallo)

    def leggi_http(self, inp):
        query = urllib.parse.urlencode({"sender_id": inp["dr_id"], "mode": "history", "limit": LIMITE_HTTP})
        try:
            with urllib.request.urlopen(f"{inp['url']}/api/getData?{query}", timeout=10) as r:
                corpo = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 0  # la DR non ha ancora dati
            raise RuntimeError(f"HTTP {e.code}") from None
        documenti = corpo.get("dati") or []
        if not documenti:
            return 0
        # copio solo le misure che non ho gia' (l'_id della DR resta in remote_id)
        collection = self.db[inp["collection"]]
        ids = [d.get("_id") for d in documenti if d.get("_id")]
        gia_copiati = {d["remote_id"] for d in collection.find({"remote_id": {"$in": ids}}, {"remote_id": 1})}
        nuove = [misura_locale(d, inp["dr_id"], d["_id"]) for d in documenti
                 if d.get("_id") and d["_id"] not in gia_copiati]
        if nuove:
            collection.insert_many(nuove)
        return len(nuove)

    # ---------------- MQTT ----------------

    def _avvia_mqtt(self, inp):
        import paho.mqtt.client as mqtt

        conf = inp["mqtt"]
        collection = self.db[inp["collection"]]
        dr_id = inp["dr_id"]

        def on_connect(client, userdata, flags, rc, *args):
            client.subscribe(conf["topic"])
            self.errori.pop(dr_id, None)
            self.log(f"{inp['dr_name']} ({inp['dt_name']}): subscribed to {conf['topic']} on {conf['broker_address']}")

        def on_message(client, userdata, msg):
            try:
                dati = json.loads(msg.payload.decode())
            except Exception:
                return
            # sul topic possono passare altre DR con lo stesso broker: tengo solo la mia
            if not isinstance(dati, dict) or dati.get("dr_id") != dr_id:
                return
            try:
                collection.insert_one(misura_locale(dati, dr_id))
            except Exception as e:
                self.errori[dr_id] = str(e)

        def on_disconnect(client, userdata, *args):
            self.errori[dr_id] = "disconnected from the MQTT broker, reconnecting"

        # paho-mqtt 2.x vuole la versione delle callback, la 1.x no
        if hasattr(mqtt, "CallbackAPIVersion"):
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
        else:
            client = mqtt.Client()
        client.on_connect = on_connect
        client.on_message = on_message
        client.on_disconnect = on_disconnect
        try:
            client.connect_async(conf["broker_address"], int(conf.get("port", 1883)), 60)
            client.loop_start()  # si riconnette da solo se il broker cade
        except Exception as e:
            self.errori[dr_id] = f"MQTT: {e}"
            self.log(f"public DR {inp['dr_name']} via MQTT: {e}")
