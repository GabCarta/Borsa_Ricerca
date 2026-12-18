"""DT pubblici: quelli che i proprietari hanno reso visibili a tutti gli utenti.
I DT privati non compaiono qui: li vede solo chi li ha creati, in My DTs.
I parametri numerici delle DR di un DT pubblico si possono usare come input dei propri servizi
(Create DT, Add service, Input data, sorgente "Public DT")."""

import streamlit as st

st.set_page_config(page_title="Public DTs", layout="wide", initial_sidebar_state="collapsed")

from indirizzi import errore, factory
from layout import badge, card, etichetta, intro, pagina_utente

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.switch_page("welcome_page.py")

with pagina_utente("pages/5_Public_DTs.py"):
    st.title("Public Digital Twins")
    intro("Digital Twins that their owners have made public. Their exposed parameters can be used as inputs "
          "of your services: <b>Create DT</b>, <b>Add service</b>, source <b>Public DT</b>.")

    with card("search"):
        etichetta("Search")
        c1, c2 = st.columns([2, 1])
        testo = c1.text_input("Search", placeholder="name or description", label_visibility="collapsed")
        categoria = c2.selectbox(
            "Category",
            ["All", "Home", "Building", "Industry", "Agriculture", "Energy", "Environment", "Health", "Other"],
            label_visibility="collapsed",
        )

    parametri = {}
    if testo.strip():
        parametri["q"] = testo.strip()
    if categoria != "All":
        parametri["category"] = categoria

    try:
        r = factory("GET", "/api/public_dt", params=parametri)
    except Exception as e:
        st.error(f"Error connecting to DT_factory: {e}")
        st.stop()
    if r.status_code != 200:
        st.error(f"Error: {errore(r)}")
        st.stop()

    dts = r.json().get("dts", [])
    if not dts:
        st.info("No public Digital Twins found.")
        st.stop()

    st.markdown(f"<p class='muted'>{len(dts)} public Digital Twin(s)</p>", unsafe_allow_html=True)
    colonne = st.columns(2)
    for i, dt in enumerate(dts):
        proprietario = "you" if dt.get("mine") else dt.get("owner_name") or "-"
        with colonne[i % 2].container(key=f"card_dt_{i}"):
            etichetta(f"{dt.get('category') or '-'} · by {proprietario}")
            st.markdown(
                f"### {dt.get('dt_name')} {badge(dt.get('status') or '-', 'on' if dt.get('mine') else '')}",
                unsafe_allow_html=True,
            )
            st.markdown(
                f"<p class='muted'>{dt.get('location') or 'no location'} · created {dt.get('created_at') or '-'}"
                f" · {len(dt.get('drs', []))} DR · {dt.get('exposed_parameters', 0)} exposed parameters</p>",
                unsafe_allow_html=True,
            )
            if dt.get("description"):
                st.write(dt["description"])

            with st.expander("Replicas and services"):
                st.write("**Digital Replicas:**")
                for dr in dt.get("drs", []):
                    # in grassetto i parametri esposti (numerici): si possono usare come input
                    esposti = dr.get("exposed", [])
                    parametri_dr = ", ".join(f"**{p}**" if p in esposti else p
                                             for p in dr.get("parameters", {})) or "-"
                    protocolli = "HTTP, MQTT" if dr.get("mqtt") else "HTTP"
                    st.write(f"- {dr.get('dr_name')}: {parametri_dr} ({protocolli})")

                st.write("**Services:**")
                for srv in dt.get("services", []):
                    ingressi = ", ".join(srv.get("inputs", [])) or "no inputs"
                    st.write(f"- {srv.get('name')} ({srv.get('service_id')}) on {ingressi}")
