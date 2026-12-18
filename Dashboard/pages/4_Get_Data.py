"""Pagina che contiene l'interfaccia grafica relativa al modulo Get Data, che permette di interrogare
il database per recuperare lo storico delle telemetrie o dati in tempo reale"""

# PAGINA USATA PER PROVA, NON PIù IN USO
import streamlit as st

st.set_page_config(page_title="Get Data", layout="wide", initial_sidebar_state="collapsed")

import requests
from indirizzi import choose_dt_dr, user_dts
from layout import card, etichetta, intro, pagina_utente

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.switch_page("welcome_page.py")

user_email = st.session_state["user_email"]

with pagina_utente("pages/4_Get_Data.py"):
    st.title("Get Data")
    intro("Read the history or the realtime data of a Digital Replica.")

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

    with card("request"):
        etichetta("Digital Replica")
        # DT e DR: i dati vanno alla porta di quella DR nel pod di quel DT
        dt_scelto, dr_scelta = choose_dt_dr()
        sender_id = dr_scelta["dr_id"]
        mode = st.radio("Mode:", ["history", "realtime"], horizontal=True)

        submit_getdata = st.button("Request Data", key="main_btn_get")

    if submit_getdata:

        params = {"mode": mode, "sender_id": sender_id}
        try:
            r = requests.get(f"{dr_scelta['url']}/api/getData", params=params)
            if r.status_code == 200:
                dati = r.json()
                st.success("Data retrieved successfully.")
                if mode == "history" and isinstance(dati.get("dati"), list):
                    st.dataframe(dati["dati"], use_container_width=True)
                else:
                    st.json(dati["dati"])
            elif r.status_code == 404:
                st.info("No data saved yet for this Digital Replica.")
            elif r.status_code == 408:
                st.warning("Timeout: No MQTT message received.")
            else:
                st.error(f"API Error {r.status_code}.")
        except Exception as e:
            st.error(f"Connection error: {e}")
