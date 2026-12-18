"""Pagina Create DT: dettagli, scelta delle DR e dei servizi, poi creazione del DT sul cluster"""

import streamlit as st

st.set_page_config(page_title="Create DT", layout="wide", initial_sidebar_state="collapsed")

import requests
from indirizzi import AUTH_URL, errore, factory, nome_input, user_dts
from layout import card, etichetta, intro, pagina_utente
from repliche import copia_dr, dt_per_dr, nome_copia

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.switch_page("welcome_page.py")

user_email = st.session_state["user_email"]

with pagina_utente("pages/1_Create_DT.py"):
    # categorie dei DT: per ora fisse, poi le gestira' l'admin
    CATEGORIE = ["Home", "Building", "Industry", "Agriculture", "Energy", "Environment", "Health", "Other"]
    TIPI_NUMERICI = ("float", "int")

    if "servizi_dt" not in st.session_state:
        st.session_state["servizi_dt"] = []  # istanze di servizio aggiunte al DT
    if "copie_dr" not in st.session_state:
        # copie di DR gia' create per questo DT {id originale: copia}: se la creazione del DT
        # fallisce e si riprova, si riusa la stessa copia invece di farne un'altra
        st.session_state["copie_dr"] = {}

    st.title("Assemble a New Digital Twin")
    intro(
        "Fill in the details, choose the <b>Digital Replicas</b> and add the <b>Services</b>, "
        "each one with its inputs and parameters."
    )

    replicas = []
    with st.spinner("Loading available DRs..."):
        try:
            r = requests.get(f"{AUTH_URL}/api/user_replicas?email={user_email}")
            if r.status_code == 200:
                replicas = r.json().get("replicas", [])
        except Exception:
            st.error("Error connecting to the central database.")

    # DT dell'utente: servono per sapere quali DR sono gia' usate e in quale DT
    try:
        usate = dt_per_dr(user_dts())
    except Exception:
        usate = {}

    # catalogo dei servizi predefiniti, con i parametri che si possono impostare
    try:
        r = factory("GET", "/api/service_catalog")
        catalogo = r.json().get("services", {}) if r.status_code == 200 else {}
    except Exception as e:
        st.error(f"Error connecting to DT_factory: {e}")
        st.stop()

    with card("details"):
        etichetta("1 · Details")
        c1, c2 = st.columns(2)
        nome_dt = c1.text_input(
            "Name", placeholder="e.g., Hydraulic Pump - Section A"
        )
        categoria = c2.selectbox("Category", CATEGORIE)
        descrizione = st.text_input("Description (optional)")
        c3, c4 = st.columns(2)
        posizione = c3.text_input("Location (optional)", placeholder="e.g., Cagliari, building B")
        visibilita = c4.radio("Visibility", ["private", "public"], horizontal=True)
        st.caption(
            f"Owner: {st.session_state.get('user_name')} ({user_email}). "
            "The creation date is set by the platform."
        )

    with card("drs"):
        etichetta("2 · Digital Replicas (DR)")
        st.caption("Optional: a DT can also have only services that don't read DR data (e.g. External ping).")

        if not replicas:
            # senza DR si puo' comunque creare un DT con soli servizi senza input
            st.info("You have no Digital Replicas yet: you can still add services that don't need DR data.")

        # le DR gia' usate compaiono con il nome del DT; se scelte, si decide se condividerle
        # (stessa chiave e stesso topic MQTT) o crearne una copia per questo DT
        def etichetta_dr(rep):
            testo = f"{rep.get('name') or rep.get('collezione')} (ID: {rep.get('device_id')})"
            if rep.get("device_id") in usate:
                testo += f" · already in DT {', '.join(usate[rep['device_id']])} · create a copy"
            return testo

        # prima le DR libere, poi quelle gia' usate
        ordinate = sorted(replicas, key=lambda rep: rep.get("device_id") in usate)
        opzioni_dr = {etichetta_dr(rep): rep for rep in ordinate}
        scelte_dr = st.multiselect(
            "Select from your library:",
            list(opzioni_dr.keys()),
            help="A DR already used in another DT can be shared (same key and MQTT topic) "
                 "or copied (same parameters, new ID, key, collection and topic).",
        )
        dr_selezionate = [opzioni_dr[nome] for nome in scelte_dr]

        nomi_esistenti = [rep.get("name") for rep in replicas] + [rep.get("collezione") for rep in replicas]
        gia_usate = [dr for dr in dr_selezionate if dr.get("device_id") in usate]
        nomi_copia = {}  # {id originale: nome della copia}, solo per le DR da copiare
        for dr in gia_usate:
            dr_id = dr["device_id"]
            copia = st.session_state["copie_dr"].get(dr_id)
            nome = copia["name"] if copia else nome_copia(dr.get("name") or "dr", nomi_esistenti)
            with st.container(key=f"card_uso_{dr_id}"):
                st.markdown(f"**{dr.get('name')}** is already in DT {', '.join(usate[dr_id])}")
                scelta = st.radio(
                    f"How to use {dr.get('name')}",
                    [f"Create a copy ({nome})", "Use the same DR"],
                    key=f"uso_{dr_id}",
                    horizontal=True,
                    label_visibility="collapsed",
                )
                if scelta.startswith("Create"):
                    st.caption("Separate device: the copy has its own key (in *DR keys*) and its own MQTT topic.")
                    nomi_esistenti.append(nome)
                    nomi_copia[dr_id] = nome
                else:
                    st.caption("Same device in more DTs: each DT stores its own data, but the key and the "
                               "MQTT topic are shared, so a command sent with Set Data reaches every DT.")
        da_copiare = [dr for dr in gia_usate if dr["device_id"] in nomi_copia]

        # porta assegnata in automatico dalla factory, nell'ordine di scelta
        for i, dr in enumerate(dr_selezionate):
            porta = 5000 if i == 0 else 5001 + i
            st.caption(f"{nomi_copia.get(dr.get('device_id'), dr.get('name'))} -> port {porta}")

        if st.button("If you don't find the DR you're looking for, create a new one..."):
            st.switch_page("pages/1_Registration.py")

    # input possibili: i parametri numerici delle DR scelte
    input_possibili = {
        f"{dr.get('name')} / {par}": {"dr_id": dr.get("device_id"), "parameter": par}
        for dr in dr_selezionate
        for par, tipo in (dr.get("parameters") or {}).items()
        if tipo in TIPI_NUMERICI
    }
    # tolgo dai servizi gli input di DR non piu' scelte (quelli dai DT pubblici restano)
    for srv in st.session_state["servizi_dt"]:
        srv["inputs"] = [x for x in srv["inputs"]
                         if x.get("source") == "public" or x in input_possibili.values()]


    def cerca_dt_pubblici(testo):
        # DT pubblici (anche degli altri utenti) per nome; la factory cerca in nome e descrizione
        try:
            r = factory("GET", "/api/public_dt", params={"q": testo} if testo else None)
        except Exception as e:
            st.error(f"Error connecting to DT_factory: {e}")
            return []
        if r.status_code != 200:
            st.error(f"Error: {errore(r)}")
            return []
        # solo quelli con almeno un parametro numerico da usare come input
        return [dt for dt in r.json().get("dts", []) if dt.get("exposed_parameters")]


    def input_data(ammessi):
        """Riquadro "Input data": sorgente My DRs o Public DT, poi l'elenco "Selected inputs"
        con gli input di tutte le sorgenti (in session_state, perche' il dialogo si ridisegna)."""
        scelti = st.session_state["input_dialogo"]
        fonte = st.radio("Source", ["My DRs", "Public DT"], horizontal=True)

        if fonte == "My DRs":
            opzioni = [k for k, v in input_possibili.items()
                       if (not ammessi or v["parameter"] in ammessi) and v not in scelti]
            if not input_possibili:
                st.caption("No DR selected in step 2: choose your DRs there, or take the data from a public DT.")
            nuovi = st.multiselect("Parameters of the DRs of this DT", opzioni, key="in_mie")
            if st.button("Add to selected inputs", key="add_mie", disabled=not nuovi):
                scelti.extend(input_possibili[x] for x in nuovi)
                st.rerun(scope="fragment")
        else:
            testo = st.text_input("Search a public DT by name", key="in_cerca")
            dts = cerca_dt_pubblici(testo.strip())
            if not dts:
                st.caption("No public DT with numeric parameters found.")
                return
            per_nome = {f"{dt['dt_name']} · by {'you' if dt.get('mine') else dt.get('owner_name') or '-'}"
                        f" · {dt.get('category') or '-'}": dt for dt in dts}
            dt = per_nome[st.selectbox("Public DT", list(per_nome))]
            # parametri esposti dal DT: quelli numerici delle sue DR
            esposti = {
                f"{dr['dr_name']} / {par}": (dr, par)
                for dr in dt.get("drs", [])
                for par in dr.get("exposed", [])
                if not ammessi or par in ammessi
            }
            nuovi = st.multiselect("Parameters exposed by this DT", list(esposti), key=f"in_pub_{dt['dt_id']}")
            protocollo = st.radio(
                "Protocol", ["HTTP", "MQTT"], horizontal=True, key="in_proto",
                help="HTTP: the service reads the data from the API of the DR. "
                     "MQTT: the service connects to the broker the DR is connected to.",
            )
            senza_mqtt = [esposti[x][0]["dr_name"] for x in nuovi
                          if protocollo == "MQTT" and not esposti[x][0].get("mqtt")]
            if senza_mqtt:
                st.warning(f"{', '.join(sorted(set(senza_mqtt)))}: no MQTT broker, use HTTP.")
            if st.button("Add to selected inputs", key="add_pub", disabled=not nuovi or bool(senza_mqtt)):
                for x in nuovi:
                    dr, par = esposti[x]
                    nuovo = {
                        "source": "public",
                        "dt_id": dt["dt_id"],
                        "dt_name": dt["dt_name"],
                        "dr_id": dr["dr_id"],
                        "dr_name": dr["dr_name"],
                        "parameter": par,
                        "protocol": protocollo.lower(),
                    }
                    if nuovo not in scelti:
                        scelti.append(nuovo)
                st.rerun(scope="fragment")


    def elenco_input():
        scelti = st.session_state["input_dialogo"]
        st.markdown("**Selected inputs**")
        if not scelti:
            st.caption("None yet.")
        nomi_dr = {dr.get("device_id"): dr.get("name") for dr in dr_selezionate}
        for j, x in enumerate(list(scelti)):
            c1, c2 = st.columns([6, 1], vertical_alignment="center")
            c1.write(nome_input(x, nomi_dr))
            if c2.button("Remove", key=f"rm_in_{j}"):
                scelti.pop(j)
                st.rerun(scope="fragment")


    @st.dialog("Add service")
    def add_service(service_id):
        voce = catalogo[service_id]
        st.caption(voce.get("description", ""))
        if voce.get("min_inputs", 0) > 0:
            st.markdown("**Input data**")
            # un servizio degli utenti puo' lavorare solo su certi parametri
            ammessi = voce.get("parameters") or {}
            if ammessi:
                st.caption(f"This service works on: {', '.join(ammessi)}")
            input_data(ammessi)
            elenco_input()
            scelti = st.session_state["input_dialogo"]
        else:
            st.caption("This service doesn't need input data.")
            scelti = []  # servizio che non legge le DR (es. External ping)
        nome = st.text_input("Name in the DT", value=voce["name"])
        st.markdown("**Service parameters**")
        params = {}
        for p in voce["params"]:
            if p["type"] == "int":
                params[p["name"]] = int(st.number_input(
                    p["label"], value=int(p["default"]), min_value=int(p.get("min", 0)), step=1))
            elif p["type"] == "str":
                params[p["name"]] = st.text_input(p["label"], value=str(p["default"]))
            else:
                params[p["name"]] = st.number_input(p["label"], value=float(p["default"]))
        if st.button("Add", type="primary"):
            if len(scelti) < voce.get("min_inputs", 0):
                st.warning(f"Choose at least {voce['min_inputs']} input.")
                return
            st.session_state["servizi_dt"].append(
                {
                    "service_id": service_id,
                    "name": nome.strip() or voce["name"],
                    "inputs": list(scelti),
                    "params": params,
                }
            )
            st.rerun()


    with card("services"):
        etichetta("3 · Services")
        if not dr_selezionate:
            st.info("No DR selected: services that read data can still use the parameters of a public DT.")
        colonne = st.columns(2)
        for i, (service_id, voce) in enumerate(catalogo.items()):
            col = colonne[i % 2]
            # i servizi proposti dagli utenti e approvati dall'admin mostrano l'autore
            autore = "" if voce.get("builtin", True) else f" · by {voce.get('author') or 'a user'}"
            col.markdown(f"**{voce['name']}**  \n<span class='muted'>{voce.get('description', '')}{autore}</span>",
                         unsafe_allow_html=True)
            # gli input possono venire dalle DR di questo DT o da un DT pubblico
            if col.button("Add", key=f"add_{service_id}"):
                st.session_state["input_dialogo"] = []  # nuovo dialogo: nessun input scelto
                add_service(service_id)

        st.divider()
        etichetta("Services in this Digital Twin")
        if not st.session_state["servizi_dt"]:
            st.caption("No services added yet. The same service can be added more than once.")
        nomi_dr = {dr.get("device_id"): dr.get("name") for dr in dr_selezionate}
        for i, srv in enumerate(list(st.session_state["servizi_dt"])):
            c_testo, c_tolto = st.container(key=f"row_srv_{i}").columns([8, 1], vertical_alignment="center")
            ingressi = ", ".join(nome_input(x, nomi_dr) for x in srv["inputs"]) or "no inputs"
            parametri = ", ".join(f"{k}={v}" for k, v in srv["params"].items())
            c_testo.write(f"{i + 1}. **{srv['name']}** ({catalogo.get(srv['service_id'], {}).get('name')}) - {ingressi} - {parametri}")
            if c_tolto.button("Remove", key=f"rm_{i}"):
                st.session_state["servizi_dt"].pop(i)
                st.rerun()

    st.write("")

    b_cancel, b_create, _ = st.columns([1, 2, 4])
    if b_cancel.button("Cancel", use_container_width=True):
        st.switch_page("pages/1_My_DTs.py")
    if b_create.button(
        "Assemble and Save Digital Twin", key="main_btn_create", use_container_width=True
    ):
        servizi = st.session_state["servizi_dt"]
        if not nome_dt.strip():
            st.warning("You must enter a name for the Digital Twin before saving it.")
        elif not dr_selezionate and not servizi:
            st.warning("Select at least one Digital Replica or add at least one service.")
        elif any(len(s["inputs"]) < catalogo.get(s["service_id"], {}).get("min_inputs", 0) for s in servizi):
            st.warning("A service has lost its inputs: add them again or remove it.")
        else:
            # DR gia' usate in un altro DT: prima creo le copie, poi il DT usa le copie
            nuovi_id = {}
            errore_copia = None
            nomi_esistenti = [rep.get("name") for rep in replicas] + [rep.get("collezione") for rep in replicas]
            for dr in da_copiare:
                copia = st.session_state["copie_dr"].get(dr["device_id"])
                if copia and copia["device_id"] in usate:
                    copia = None  # la copia e' finita in un altro DT nel frattempo: ne serve una nuova
                if not copia:
                    with st.spinner(f"Creating a copy of {dr.get('name')}..."):
                        copia, errore_copia = copia_dr(dr, nomi_esistenti, user_email)
                    if errore_copia:
                        break
                    st.session_state["copie_dr"][dr["device_id"]] = copia
                nomi_esistenti.append(copia["name"])
                nuovi_id[dr["device_id"]] = copia["device_id"]
            if errore_copia:
                st.error(f"Copy of the DR not created: {errore_copia}")
                st.stop()

            # gli input dei servizi che leggevano la DR originale ora leggono la copia
            servizi = [
                dict(s, inputs=[
                    dict(x, dr_id=nuovi_id[x["dr_id"]])
                    if x.get("source") != "public" and x.get("dr_id") in nuovi_id else x
                    for x in s["inputs"]
                ])
                for s in servizi
            ]
            # l'utente lo ricava la factory dal token del login
            payload_dt = {
                "dt_name": nome_dt.strip(),
                "description": descrizione,
                "category": categoria,
                "location": posizione,
                "visibility": visibilita,
                "drs": [{"dr_id": nuovi_id.get(dr.get("device_id"), dr.get("device_id"))} for dr in dr_selezionate],
                "services": servizi,
            }

            cambio_pagina_autorizzato = False

            with st.spinner("Saving to the database and deploying on K3s."):
                try:
                    res_create = factory("POST", "/api/create_dt", json=payload_dt, timeout=60)
                    if res_create.status_code == 201:
                        st.success("Build and save successful!")
                        st.session_state["servizi_dt"] = []
                        copie = st.session_state.pop("copie_dr", {})
                        if copie:
                            # messaggio mostrato in My DTs
                            st.session_state["msg_my_dts"] = (
                                "Copies created for this DT: "
                                + ", ".join(c["name"] for c in copie.values())
                                + ". Their keys are in DR keys."
                            )
                        cambio_pagina_autorizzato = True
                    else:
                        st.error(f"Error while creating the DT: {errore(res_create)}")
                except Exception as e:
                    st.error(f"Errore durante la creazione: {e}")

            if cambio_pagina_autorizzato:
                st.switch_page("pages/1_My_DTs.py")
