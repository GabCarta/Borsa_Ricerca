"""
This is the admin panel page. It is only accessible to users with the "admin" role.
It provides an overview of the system, including user management,
 digital replica management, and parameter requests.
"""

import os
import streamlit as st
import requests

st.set_page_config(
    page_title="Overview", layout="wide", initial_sidebar_state="collapsed"
)

from indirizzi import AUTH_URL  # indirizzi dei componenti di gestione
from layout import AGGIORNA, BASE_DIR, card, pagina_admin

THIS_PAGE = "Admin_panel/1_Overview.py"

# barra, menu e card stanno in layout.py (pagina_admin); qui solo le righe di "To handle"
CSS_PAGINA = """
.st-key-card_todo {gap: 0;}
.st-key-card_todo .box-label {padding-bottom: .4rem;}
[class*="st-key-todo_"] {border-bottom: 1px dashed #E5E7EB; padding: .35rem 0;}
[class*="st-key-todo_"] .stMarkdown, [class*="st-key-todo_"] .stMarkdown * {margin: 0 !important;}
.st-key-todo_services {border-bottom: none;}   /* l'ultima riga non ha la linea sotto */
[class*="st-key-todo_"] .badge {min-width: 1.6rem; text-align: center; margin-left: .5rem;}
/* "Open ›" allineato a destra nella sua colonna */
[class*="st-key-todo_"] [data-testid="stColumn"]:last-child [data-testid="stVerticalBlock"] {align-items: flex-end;}
[class*="st-key-todo_"] [data-testid="stPageLink"] p {color: #6B7280; font-size: .88rem;}
"""


# st.page_link va in errore se il file non esiste: in quel caso mostro la voce disabilitata
def link_pagina(file, label):
    if os.path.exists(os.path.join(BASE_DIR, file)):
        st.page_link(file, label=label)
    else:
        st.page_link(THIS_PAGE, label=label, disabled=True)


# chiede all'API i numeri della pagina; se qualcosa va storto restituisce None
def carica_overview():
    try:
        risposta = requests.get(
            f"{AUTH_URL}/api/count_request",
            params={"email": st.session_state["user_email"]},
            timeout=5,
        )
        if risposta.status_code == 200:
            return risposta.json()
        st.toast(
            risposta.json().get(
                "error", f"Error loading the overview ({risposta.status_code})"
            )
        )
    except Exception as e:
        st.toast(f"Error connecting to the server: {e}")
    return None


# return the number of request
def numero(dati, *chiavi):
    valore = dati
    for chiave in chiavi:
        if not isinstance(valore, dict):
            return "—"
        valore = valore.get(chiave)
    return "—" if valore is None else valore


# contatori e To handle: si ridisegnano da soli ogni AGGIORNA secondi, senza ricaricare la pagina
@st.fragment(run_every=AGGIORNA)
def aggiorna():
    dati = carica_overview()
    # counter of different type of requests
    contatori = [
        ("users", "Users", numero(dati, "users")),
        ("dt", "Digital Twins", numero(dati, "digital_twins")),
        ("pending", "Pending requests", numero(dati, "pending", "total")),
    ]
    for colonna, (chiave, etichetta, valore) in zip(st.container(key="griglia_stat").columns(3), contatori):
        with colonna.container(key=f"card_stat_{chiave}"):
            st.markdown(
                f"<div class='box-label'>{etichetta}</div><div class='stat-num'>{valore}</div>",
                unsafe_allow_html=True,
            )

    # box of requests
    da_gestire = [
        ("registrations", "Registration requests", "Admin_panel/2_User.py"),
        ("parameters", "New parameter requests", "Admin_panel/5_Parameter_requests.py"),
        ("services", "Services under review", "Admin_panel/6_Service_review.py"),
    ]
    with card("todo"):
        st.markdown(
            "<div class='box-label'>To handle</div>", unsafe_allow_html=True
        )
        for chiave, etichetta, pagina in da_gestire:
            valore = numero(dati, "pending", chiave)
            classe = (
                "badge on" if isinstance(valore, int) and valore > 0 else "badge"
            )
            c_testo, c_link = st.container(key=f"todo_{chiave}").columns(
                [6, 1], vertical_alignment="center"
            )
            c_testo.markdown(
                f"{etichetta}<span class='{classe}'>{valore}</span>",
                unsafe_allow_html=True,
            )
            with c_link:
                link_pagina(pagina, "Open ›")


with pagina_admin(THIS_PAGE, CSS_PAGINA):
    st.title("Overview")
    aggiorna()
