"""Pagina DR parameters: l'admin gestisce la lista dei parametri che gli utenti scelgono per le DR"""

import streamlit as st

st.set_page_config(page_title="DR parameters", layout="wide", initial_sidebar_state="collapsed")

import requests
from indirizzi import AUTH_URL, errore
from layout import badge, card, etichetta, intro, pagina_admin

THIS_PAGE = "Admin_panel/4_DR_Parameters.py"
TIPI = ["float", "int", "string"]

CSS_PAGINA = """
[class*="st-key-row_"] {padding: .4rem 0;}
.reason {color: #6B7280; font-size: .82rem;}
.unit {color: #6B7280; font-size: .9rem;}
.col-head {color: #9CA3AF; font-size: .72rem; text-transform: uppercase; letter-spacing: .05em;}
[class*="st-key-del_"] button {color: #6B7280;}
"""


def admin_email():
    return st.session_state.get("user_email")


def carica_parametri():
    try:
        r = requests.get(f"{AUTH_URL}/api/admin/parameters", params={"email": admin_email()}, timeout=5)
        if r.status_code == 200:
            return r.json()["parameters"]
        st.error(errore(r))
    except Exception as e:
        st.error(f"Error connecting to the server: {e}")
    return None


# chiamata ad Authentication; il messaggio si mostra dopo il rerun
def chiama(metodo, percorso, **kwargs):
    try:
        r = requests.request(metodo, f"{AUTH_URL}{percorso}", timeout=5, **kwargs)
        messaggio = r.json().get("message") or errore(r)
    except Exception as e:
        messaggio = f"Error connecting to the server: {e}"
    st.session_state["msg_parametri"] = messaggio
    st.rerun()


@st.dialog("Edit parameter")
def modifica(p):
    st.markdown(f"**{p['name']}**")
    unita = st.text_input("Unit", value=p.get("unit") or "")
    usato = p["used_by"] > 0
    tipo = st.selectbox("Type", TIPI, index=TIPI.index(p["type"]) if p["type"] in TIPI else 0, disabled=usato)
    if usato:
        st.caption(f"Used by {p['used_by']} Digital Replica(s): the type can't change.")
    if st.button("Save", type="primary"):
        chiama("PUT", f"/api/admin/parameters/{p['name']}",
               json={"email": admin_email(), "unit": unita, "type": tipo})


with pagina_admin(THIS_PAGE, CSS_PAGINA):
    st.title("DR parameters")
    intro("The parameters users can choose when they create a Digital Replica. "
          "A parameter used by a DR can't be deleted and keeps its type.")

    messaggio = st.session_state.pop("msg_parametri", None)
    if messaggio:
        st.toast(messaggio)

    parametri = carica_parametri()
    if parametri is None:
        st.stop()

    # ---------- nuovo parametro ----------
    with card("add"):
        etichetta("Add a parameter")
        with st.form("nuovo_parametro", border=False, clear_on_submit=True):
            c_nome, c_unita, c_tipo, c_btn = st.columns([3, 2, 2, 1.3], vertical_alignment="bottom")
            nome = c_nome.text_input("Name", placeholder="e.g. VOC")
            unita = c_unita.text_input("Unit", placeholder="e.g. ppb")
            tipo = c_tipo.selectbox("Type", TIPI)
            aggiungi = c_btn.form_submit_button("Add", type="primary", use_container_width=True)
        if aggiungi:
            if not nome.strip():
                st.warning("Insert the parameter name.")
            elif nome.strip().lower() in [p["name"].lower() for p in parametri]:
                st.warning("This parameter is already in the list.")
            else:
                chiama("POST", "/api/admin/parameters",
                       json={"email": admin_email(), "name": nome.strip(), "unit": unita, "type": tipo})

    # ---------- lista ----------
    with card("list"):
        etichetta(f"Parameter list · {len(parametri)}")
        cerca = st.text_input("Search", placeholder="parameter name",
                              label_visibility="collapsed").strip().lower()
        scelti = [p for p in parametri if cerca in p["name"].lower()]
        if not scelti:
            st.markdown("<span class='muted'>No parameters found.</span>", unsafe_allow_html=True)
        else:
            h = st.columns([3, 1.5, 1.5, 2, 1, 1])
            for col, testo in zip(h, ["Name", "Unit", "Type", "Used by", "", ""]):
                col.markdown(f"<div class='col-head'>{testo}</div>", unsafe_allow_html=True)

        for p in scelti:
            with st.container(key=f"row_{p['name']}"):
                c_nome, c_unita, c_tipo, c_uso, c_mod, c_del = st.columns(
                    [3, 1.5, 1.5, 2, 1, 1], vertical_alignment="center")
                c_nome.markdown(f"**{p['name']}**")
                c_unita.markdown(f"<span class='unit'>{p.get('unit') or '-'}</span>", unsafe_allow_html=True)
                c_tipo.markdown(badge(p.get("type") or "-"), unsafe_allow_html=True)
                c_uso.markdown(
                    f"<span class='reason'>{p['used_by']} DR</span>" if p["used_by"]
                    else "<span class='reason'>not used</span>",
                    unsafe_allow_html=True,
                )
                if c_mod.button("Edit", key=f"edit_{p['name']}", use_container_width=True):
                    modifica(p)
                if c_del.button("Delete", key=f"del_{p['name']}", use_container_width=True,
                                disabled=p["used_by"] > 0,
                                help="Used by some Digital Replicas" if p["used_by"] else None):
                    chiama("DELETE", f"/api/admin/parameters/{p['name']}", params={"email": admin_email()})

    st.caption("Parameters in Parameter/parameter.yml are loaded again when the dashboard restarts: "
               "to remove one for good, delete it from that file too.")
