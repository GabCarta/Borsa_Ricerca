"""Pagina Parameter requests: l'admin approva o rifiuta i parametri chiesti dagli utenti"""

import requests
import streamlit as st

st.set_page_config(
    page_title="Parameter requests", layout="wide", initial_sidebar_state="collapsed"
)

HOME = "welcome_page.py"
THIS_PAGE = "Admin_panel/5_Parameter_requests.py"
from indirizzi import AUTH_URL  # indirizzi dei componenti di gestione
from layout import pagina_admin

if not st.session_state.get("logged_in"):
    st.switch_page(HOME)
if st.session_state.get("user_role") != "admin":
    st.switch_page("pages/1_My_DTs.py")

AGGIORNA = "15s"  # ogni quanto la lista si aggiorna da sola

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
"""


# ---------- PASSO 3: funzioni di supporto ----------

# chiede le richieste pending; se qualcosa va storto restituisce una lista vuota
def carica_richieste():
    try:
        risposta = requests.get(
            f"{AUTH_URL}/api/parameter_requests",
            params={"email": st.session_state["user_email"]},
            timeout=5,
        )
        if risposta.status_code == 200:
            return risposta.json()["requests"]
        st.error(
            risposta.json().get(
                "error", f"Error loading the requests ({risposta.status_code})"
            )
        )
    except Exception as e:
        st.error(f"Error connecting to the server: {e}")
    return []


# manda la decisione dell'admin: "accepted" oppure "rejected"
def decidi(id_richiesta, decisione):
    try:
        risposta = requests.post(
            f"{AUTH_URL}/api/review_parameter_request",
            timeout=5,
            json={
                "email": st.session_state["user_email"],
                "id": id_richiesta,
                "decision": decisione,
            },
        )
        messaggio = risposta.json().get("message") or risposta.json().get("error")
    except Exception as e:
        messaggio = f"Error connecting to the server: {e}"
    # salvo il messaggio e lo mostro dopo il rerun, così la lista è già aggiornata
    st.session_state["msg_richieste"] = messaggio
    st.rerun()


# ---------- PASSO 4: barra superiore ----------
with pagina_admin(THIS_PAGE, CSS_PAGINA):
    st.title("Parameter requests")

    # messaggio dell'ultima Approve/Reject (pop lo toglie: si vede una volta sola)
    messaggio = st.session_state.pop("msg_richieste", None)
    if messaggio:
        st.toast(messaggio)

    # si ridisegna da solo ogni AGGIORNA secondi, senza ricaricare la pagina
    @st.fragment(run_every=AGGIORNA)
    def aggiorna():
        richieste = carica_richieste()

        with st.container(key="pending"):
            st.markdown(
                "<div class='box-label'>Pending requests</div>", unsafe_allow_html=True
            )
            if not richieste:
                st.markdown(
                    "<span class='muted'>No pending requests.</span>",
                    unsafe_allow_html=True,
                )

            for r in richieste:
                id_r = r["_id"]
                c_testo, c_approve, c_reject = st.container(key=f"req_{id_r}").columns(
                    [6, 1, 1], vertical_alignment="center"
                )

                # "solar radiation · W/m²  from mario@..."  e sotto il motivo, se c'è
                unita = f" · <b>{r['unit']}</b>" if r.get("unit") else ""
                testo = f"{r['name']}{unita} <span class='muted'>({r['type']}) from {r['email']}</span>"
                if r.get("reason"):
                    testo += f"<div class='reason'>{r['reason']}</div>"
                c_testo.markdown(testo, unsafe_allow_html=True)

                if c_approve.button(
                    "Approve", key=f"approve_{id_r}", use_container_width=True
                ):
                    decidi(id_r, "accepted")
                if c_reject.button(
                    "Reject", key=f"reject_{id_r}", use_container_width=True
                ):
                    decidi(id_r, "rejected")

    aggiorna()
