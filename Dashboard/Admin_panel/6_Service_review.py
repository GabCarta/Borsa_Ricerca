"""Pagina Service review: l'admin approva o rifiuta i servizi proposti dagli utenti"""

import requests
import streamlit as st

st.set_page_config(
    page_title="Service review", layout="wide", initial_sidebar_state="collapsed"
)

HOME = "welcome_page.py"
THIS_PAGE = "Admin_panel/6_Service_review.py"
from indirizzi import errore, factory  # chiamate alla factory con il token del login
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

/* riquadri con una riga per servizio, separata da una linea tratteggiata */
.st-key-box {border: 1px solid #E5E7EB; border-radius: 14px; padding: 1rem 1.2rem; gap: 0;
              background: #FFFFFF; box-shadow: 0 2px 12px rgba(17, 24, 39, .05);}
[class*="st-key-svc_"] {border-bottom: 1px dashed #E5E7EB; padding: .6rem 0;}
.tag {display: inline-block; font-size: .72rem; padding: .05rem .45rem; border-radius: 6px;
       background: #F3F4F6; color: #4B5563; margin-left: .3rem;}
.tag-on {background: #ECFDF5; color: #047857;}
.tag-off {background: #FEF2F2; color: #B91C1C;}
"""


# ---------- PASSO 3: funzioni di supporto ----------

# richieste in attesa, con il codice; se qualcosa va storto restituisce una lista vuota
def carica_richieste():
    try:
        r = factory("GET", "/api/service_requests", params={"status": "pending"})
        if r.status_code == 200:
            return r.json()["requests"]
        st.error(errore(r))
    except Exception as e:
        st.error(f"Error connecting to DT_factory: {e}")
    return []


# manda la decisione dell'admin: "accepted" oppure "rejected", con il motivo facoltativo
def decidi(id_richiesta, decisione, motivo):
    try:
        r = factory(
            "POST",
            f"/api/service_requests/{id_richiesta}/review",
            json={"decision": decisione, "reason": motivo},
        )
        messaggio = r.json().get("message") or errore(r)
        for e in r.json().get("errors", []):
            messaggio += f" - {e}"
    except Exception as e:
        messaggio = f"Error connecting to DT_factory: {e}"
    # salvo il messaggio e lo mostro dopo il rerun, così la lista è già aggiornata
    st.session_state["msg_servizi"] = messaggio
    st.rerun()


# ---------- PASSO 4: barra superiore ----------
with pagina_admin(THIS_PAGE, CSS_PAGINA):
    st.title("Service review")
    st.caption(
        "Services proposed by the users. The file already passed the automatic checks "
        "(structure, allowed imports, no eval/exec/open): read the code before approving. "
        "An approved service goes into the catalog of Create DT for every user, "
        "and its new DR parameters into the parameter list."
    )

    messaggio = st.session_state.pop("msg_servizi", None)
    if messaggio:
        st.toast(messaggio)

    # si ridisegna da solo ogni AGGIORNA secondi, senza ricaricare la pagina
    @st.fragment(run_every=AGGIORNA)
    def aggiorna():
        richieste = carica_richieste()

        with st.container(key="box"):
            st.markdown("<div class='box-label'>Pending requests</div>", unsafe_allow_html=True)
            if not richieste:
                st.markdown("<span class='muted'>No pending requests.</span>", unsafe_allow_html=True)

            for r in richieste:
                id_r = r["request_id"]
                meta = r["service"]
                with st.container(key=f"svc_{id_r}"):
                    st.markdown(
                        f"<b>{meta['name']}</b> <span class='muted'>from {r['owner_email']} · "
                        f"{r['created_at']} · {r.get('filename', '')}</span>"
                        f"<div class='reason'>{meta.get('description', '')}</div>",
                        unsafe_allow_html=True,
                    )
                    if r.get("note"):
                        st.markdown(f"<div class='reason'>Note: {r['note']}</div>", unsafe_allow_html=True)
                    nuovi = r.get("new_parameters") or {}
                    if nuovi:
                        # entrano nella parameter list solo se il servizio viene approvato
                        st.markdown(
                            "<div class='reason'>New parameters, added with the service: "
                            + ", ".join(f"<b>{n}</b> · {v['unit'] or 'no unit'} ({v['type']})" for n, v in nuovi.items())
                            + "</div>",
                            unsafe_allow_html=True,
                        )
                    with st.expander("Details and code"):
                        st.markdown(f"Minimum inputs: **{meta['min_inputs']}**")
                        if meta.get("parameters"):
                            st.markdown(f"Works on the DR parameters: **{', '.join(meta['parameters'])}**")
                        st.table(
                            [
                                {"name": p["name"], "type": p["type"], "default": str(p["default"]),
                                 "min": str(p.get("min", "")), "label": p["label"]}
                                for p in meta["params"]
                            ]
                        )
                        for a in r.get("warnings", []):
                            st.warning(a)
                        st.code(r.get("code", ""), language="python", line_numbers=True)
                    c_motivo, c_approve, c_reject = st.columns([6, 1, 1], vertical_alignment="bottom")
                    motivo = c_motivo.text_input(
                        "Reason (optional, the user reads it)", key=f"reason_{id_r}"
                    )
                    if c_approve.button("Approve", key=f"approve_{id_r}", use_container_width=True):
                        decidi(id_r, "accepted", motivo)
                    if c_reject.button("Reject", key=f"reject_{id_r}", use_container_width=True):
                        decidi(id_r, "rejected", motivo)

    aggiorna()
