"""Pagina DR keys: le chiavi di sicurezza per inviare dati e comandi alle DR create"""

import streamlit as st

st.set_page_config(page_title="DR keys", layout="wide", initial_sidebar_state="collapsed")

import requests
from indirizzi import AUTH_URL
from layout import card, etichetta, intro, pagina_utente

if 'logged_in' not in st.session_state or not st.session_state['logged_in']:
    st.switch_page("welcome_page.py")

with pagina_utente("pages/4_Gestione_Chiavi.py"):
    st.title("Management of DR Keys")
    intro(f"Security keys associated with the account: <b>{st.session_state['user_email']}</b>")

    with st.spinner("Retrieving keys from the database..."):
        try:
            url = f"{AUTH_URL}/api/user_replicas?email={st.session_state['user_email']}"
            r = requests.get(url)

            if r.status_code == 200:
                replicas = r.json().get("replicas", [])

                if not replicas:
                    st.info("You have not registered any devices yet. Your security keys will appear here.")
                else:
                    lista_tabella = []
                    for rep in replicas:
                        lista_tabella.append({
                            "Sender ID": rep.get("device_id"),
                            "Collezione DB": rep.get("collezione"),
                            "Security Key": rep.get("key")
                        })

                    with card("keys"):
                        etichetta("Keys")
                        st.dataframe(lista_tabella, use_container_width=True, hide_index=True)

            else:
                st.error(f"API Error ({r.status_code}): Make sure you have rebuilt the 'authentication' container.")

        except Exception as e:
            st.error("Unable to connect to the central database to read the keys.")
