"""Pagina che contiene l'interfaccia grafica relativa al modulo Set Data,
che permette di inviare comandi ai dispositivi registrati"""

# PAGINA USATA PER PROVA, NON PIù IN USO
import streamlit as st

st.set_page_config(page_title="Set Data", layout="wide", initial_sidebar_state="collapsed")

import requests
from indirizzi import choose_dt_dr, user_dts
from layout import card, etichetta, intro, pagina_utente

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.switch_page("welcome_page.py")

user_email = st.session_state["user_email"]

with pagina_utente("pages/2_Set_Data.py"):
    st.title("Set Data")
    intro("Send a command to a device through its Digital Replica (MQTT).")

    try:
        dts = user_dts()
    except Exception:
        st.error("Error connecting to DT_factory for reading DTs.")
        st.stop()
    if not dts:
        st.info("You have not assembled any Digital Twins yet. Create one below!")
        if st.button("Create a Digital Twin", key="main_btn_empty"):
            st.switch_page("pages/1_Create_DT.py")
        st.stop()

    with card("auth"):
        etichetta("1 · Authentication")
        col1, col2 = st.columns(2)
        # DT e DR: i dati vanno alla porta di quella DR nel pod di quel DT
        dt_scelto, dr_scelta = choose_dt_dr((col1, col2))
        sender_id = dr_scelta["dr_id"]
        security_key = st.text_input("Security Key", type="password")

    with card("target"):
        etichetta("2 · Target")
        device_id = dr_scelta.get("collection", "")
        st.text_input("Collection Name", value=device_id, disabled=True)

    with card("payload"):
        etichetta("3 · Payload building")
        # un campo per ogni parametro scelto in registrazione, con il suo tipo
        parametri = dr_scelta.get("parameters", {})
        if not parametri:
            st.info("This Digital Replica has no parameters.")

        payload_dati = {}
        colonne = st.columns(2)
        for i, (nome, tipo) in enumerate(parametri.items()):
            col = colonne[i % 2]
            includi = col.checkbox(
                f"Include '{nome}'", value=True, key=f"inc_{sender_id}_{nome}"
            )
            chiave = f"val_{sender_id}_{nome}"
            if isinstance(tipo, list):
                valore = col.selectbox(nome, tipo, disabled=not includi, key=chiave)
            elif tipo == "float":
                valore = col.number_input(
                    nome, value=0.0, step=0.1, disabled=not includi, key=chiave
                )
            elif tipo == "int":
                valore = int(
                    col.number_input(
                        nome, value=0, step=1, disabled=not includi, key=chiave
                    )
                )
            else:
                valore = col.text_input(nome, disabled=not includi, key=chiave)
            if includi:
                payload_dati[nome] = valore

        st.write("")
        btn_label = "Send Data"
        submit_btn = st.button(btn_label, key="main_btn_send")

    if submit_btn:
        if not security_key:
            st.warning("Security Key missing.")
        elif not payload_dati:
            st.warning("Select at least one parameter.")
        else:
            payload = {
                "sender_id": sender_id,
                "security_key": security_key,
                "id": device_id,
            }
            payload.update(payload_dati)

            try:
                risposta = requests.post(
                    f"{dr_scelta['url']}/api/setData", json=payload
                )
                if risposta.status_code == 200:
                    st.success("Data sent successfully!")
                    st.json(risposta.json())
                else:
                    st.error(
                        f" API Error: {risposta.status_code} - Details: {risposta.text}"
                    )
            except Exception:
                st.error("Connection error.")
