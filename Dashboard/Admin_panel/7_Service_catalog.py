"""Pagina Service catalog: servizi predefiniti e servizi degli utenti approvati dall'admin"""

import requests
import streamlit as st

st.set_page_config(
    page_title="Service catalog", layout="wide", initial_sidebar_state="collapsed"
)

HOME = "welcome_page.py"
THIS_PAGE = "Admin_panel/7_Service_catalog.py"
from indirizzi import errore, factory  # chiamate alla factory con il token del login
from layout import pagina_admin

if not st.session_state.get("logged_in"):
    st.switch_page(HOME)
if st.session_state.get("user_role") != "admin":
    st.switch_page("pages/1_My_DTs.py")


# barra, menu e card stanno in layout.py (pagina_admin); qui solo le regole di questa pagina
CSS_PAGINA = """
[class*="st-key-req_"] .stMarkdown, [class*="st-key-req_"] .stMarkdown * {margin: 0 !important;}
/* riquadro Pending requests, una riga per richiesta separata da una linea tratteggiata */
.st-key-pending {border: 1px solid #E5E7EB; border-radius: 14px; padding: 1rem 1.2rem; gap: 0;
                  background: #FFFFFF; box-shadow: 0 2px 12px rgba(17, 24, 39, .05);}
.box-label {color: #6B7280; font-size: .78rem; text-transform: uppercase; letter-spacing: .05em; padding-bottom: .4rem;}
[class*="st-key-req_"] {border-bottom: 1px dashed #E5E7EB; padding: .45rem 0;}
.muted {color: #6B7280; font-size: .85rem;}
.reason {color: #6B7280; font-size: .8rem;}
/* Approve con il bordo scuro, Reject grigio, come nel mockup */
[class*="st-key-approve_"] button {border: 1.5px solid #374151; font-weight: 600;}
[class*="st-key-reject_"] button {color: #6B7280;}

/* riquadri con una riga per servizio, separata da una linea tratteggiata */
.st-key-box, .st-key-box_builtin {border: 1px solid #E5E7EB; border-radius: 14px; padding: 1rem 1.2rem; gap: 0;
              background: #FFFFFF; box-shadow: 0 2px 12px rgba(17, 24, 39, .05);}
[class*="st-key-svc_"] {border-bottom: 1px dashed #E5E7EB; padding: .6rem 0;}
.tag {display: inline-block; font-size: .72rem; padding: .05rem .45rem; border-radius: 6px;
       background: #F3F4F6; color: #4B5563; margin-left: .3rem;}
.tag-on {background: #ECFDF5; color: #047857;}
.tag-off {background: #FEF2F2; color: #B91C1C;}
"""


# ---------- PASSO 3: funzioni di supporto ----------

# tutti i servizi: predefiniti e approvati (anche disattivati), con il codice
def carica_catalogo():
    try:
        r = factory("GET", "/api/admin/service_catalog")
        if r.status_code == 200:
            return r.json()["services"]
        st.error(errore(r))
    except Exception as e:
        st.error(f"Error connecting to DT_factory: {e}")
    return []


def attiva(service_id, attivo):
    try:
        r = factory("PUT", f"/api/admin/service_catalog/{service_id}", json={"active": attivo})
        messaggio = r.json().get("message") or errore(r)
    except Exception as e:
        messaggio = f"Error connecting to DT_factory: {e}"
    st.session_state["msg_catalogo"] = messaggio
    st.rerun()


# ---------- PASSO 4: barra superiore ----------
with pagina_admin(THIS_PAGE, CSS_PAGINA):
    st.title("Service catalog")
    st.caption(
        "The services users can add to a Digital Twin. A disabled service disappears from "
        "Create DT; the DTs that already use it keep working with their copy of the code."
    )

    messaggio = st.session_state.pop("msg_catalogo", None)
    if messaggio:
        st.toast(messaggio)

    servizi = carica_catalogo()
    predefiniti = [s for s in servizi if s.get("builtin")]
    utenti = [s for s in servizi if not s.get("builtin")]

    with st.container(key="box"):
        st.markdown(
            f"<div class='box-label'>User services ({len(utenti)})</div>", unsafe_allow_html=True
        )
        if not utenti:
            st.markdown(
                "<span class='muted'>No user services yet: they arrive from Service review.</span>",
                unsafe_allow_html=True,
            )
        for s in utenti:
            sid = s["service_id"]
            with st.container(key=f"svc_{sid}"):
                c_testo, c_azione = st.columns([6, 1.4], vertical_alignment="center")
                stato = ("<span class='tag tag-on'>active</span>" if s.get("active")
                         else "<span class='tag tag-off'>disabled</span>")
                c_testo.markdown(
                    f"<b>{s['name']}</b>{stato}<span class='tag'>{sid}</span>"
                    f"<div class='reason'>{s.get('description', '')}</div>"
                    f"<div class='muted'>by {s.get('author_email') or s.get('author')} · approved "
                    f"{s.get('approved_at')} · used in {s.get('used_by', 0)} DT</div>",
                    unsafe_allow_html=True,
                )
                if s.get("active"):
                    if c_azione.button("Disable", key=f"off_{sid}", use_container_width=True):
                        attiva(sid, False)
                elif c_azione.button("Enable", key=f"on_{sid}", use_container_width=True):
                    attiva(sid, True)
                with st.expander("Code"):
                    st.code(s.get("code", ""), language="python", line_numbers=True)

    st.write("")
    with st.container(key="box_builtin"):
        st.markdown(
            f"<div class='box-label'>Built-in services ({len(predefiniti)})</div>",
            unsafe_allow_html=True,
        )
        for s in predefiniti:
            with st.container(key=f"svc_{s['service_id']}"):
                st.markdown(
                    f"<b>{s['name']}</b><span class='tag'>{s['service_id']}</span>"
                    f"<div class='reason'>{s.get('description', '')}</div>",
                    unsafe_allow_html=True,
                )
