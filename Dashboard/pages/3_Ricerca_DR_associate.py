"""Pagina My Digital Replicas: le DR (collezioni) registrate con l'email dell'utente"""

import streamlit as st

st.set_page_config(page_title="My Digital Replicas", layout="wide", initial_sidebar_state="collapsed")

import requests
from indirizzi import AUTH_URL, user_dts
from layout import badge, card, etichetta, intro, pagina_utente
from repliche import dt_per_dr

if 'logged_in' not in st.session_state or not st.session_state['logged_in']:
    st.switch_page("welcome_page.py")

with pagina_utente("pages/3_Ricerca_DR_associate.py"):
    c_titolo, c_nuova = st.columns([5, 1.3], vertical_alignment="bottom")
    c_titolo.title("My Digital Replicas")
    if c_nuova.button("New Digital Replica", key="main_btn_new", use_container_width=True):
        st.switch_page("pages/1_Registration.py")
    intro("Digital Replicas associated with your <b>user email</b> and the Digital Twin each one is in.")

    # DT dell'utente, per sapere in quale DT e' ogni DR
    try:
        usate = dt_per_dr(user_dts())
    except Exception:
        usate = None
        st.warning("DT_factory is not responding: the linked Digital Twins can't be shown.")

    with st.spinner("Searching..."):
        try:
            url = f"{AUTH_URL}/api/user_replicas?email={st.session_state['user_email']}"
            r = requests.get(url)

            if r.status_code == 200:
                replicas = r.json().get("replicas", [])
                if not replicas:
                    st.info("You have not registered any devices yet. Your Digital Replicas will appear here.")
                else:
                    with card("replicas"):
                        etichetta(f"{len(replicas)} Digital Replica(s) associated with your account")
                        with st.container(key="list_replicas"):
                            for i, rep in enumerate(replicas):
                                nome_collezione = rep.get("collezione", "Nome Sconosciuto")
                                device_id = rep.get("device_id", "N/A")
                                parametri = ", ".join((rep.get("parameters") or {}).keys()) or "-"
                                # al posto della collection: il DT a cui e' collegata la DR
                                if usate is None:
                                    collegato = ""
                                elif device_id in usate:
                                    collegato = badge("DT " + ", ".join(usate[device_id]), "on")
                                else:
                                    collegato = badge("not in a DT")
                                with st.container(key=f"row_{i}"):
                                    st.markdown(f"**{rep.get('name') or nome_collezione}** {collegato}",
                                                unsafe_allow_html=True)
                                    st.markdown(f"<span class='muted'>Authorized Device ID: <code>{device_id}</code> "
                                                f"· parameters: {parametri}</span>", unsafe_allow_html=True)
                                    with st.expander("Full structure (JSON)"):
                                        st.json(rep)

            else:
                st.error(f"API Error ({r.status_code}): Make sure you have rebuilt the 'authentication' container.")
        except Exception:
            st.error("Unable to connect to the central database to read the collections.")
