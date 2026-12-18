"""Pagina Digital Twins: l'admin vede i DT di tutti gli utenti, li avvia, li ferma o li cancella"""

import streamlit as st

st.set_page_config(page_title="Digital Twins", layout="wide", initial_sidebar_state="collapsed")

from indirizzi import errore, factory
from layout import AGGIORNA, badge, card, etichetta, intro, pagina_admin

THIS_PAGE = "Admin_panel/3_Digital_Twin.py"
COLORI = {"running": "ok", "starting": "warn", "stopped": "", "missing": "err", "unknown": ""}

CSS_PAGINA = """
[class*="st-key-row_"] {padding: .55rem 0;}
.reason {color: #6B7280; font-size: .82rem;}
"""


def carica_dt():
    try:
        # all=1: con il token dell'admin la factory restituisce i DT di tutti; state=1: stato letto da K3s
        r = factory("GET", "/api/user_dt", params={"all": 1, "state": 1})
        if r.status_code == 200:
            return r.json()["dts"]
        st.error(errore(r))
    except Exception as e:
        st.error(f"Error connecting to DT_factory: {e}")
    return None


def azione(metodo, percorso, messaggio):
    try:
        r = factory(metodo, percorso)
        st.session_state["msg_dt"] = messaggio if r.status_code == 200 else f"Error: {errore(r)}"
    except Exception as e:
        st.session_state["msg_dt"] = f"Error connecting to DT_factory: {e}"
    st.session_state.pop("dt_da_cancellare", None)
    st.rerun()


with pagina_admin(THIS_PAGE, CSS_PAGINA):
    st.title("Digital Twins")
    intro("Digital Twins of every user, with the real state of their pod on K3s.")

    messaggio = st.session_state.pop("msg_dt", None)
    if messaggio:
        st.toast(messaggio)

    # si ridisegna da solo ogni AGGIORNA secondi, senza ricaricare la pagina
    @st.fragment(run_every=AGGIORNA)
    def aggiorna():
        dts = carica_dt()
        if dts is None:
            st.stop()

        contatori = [
            ("total", "Digital Twins", len(dts)),
            ("running", "Running", sum(d.get("state") == "running" for d in dts)),
            ("public", "Public", sum(d.get("visibility") == "public" for d in dts)),
        ]
        for colonna, (chiave, nome, valore) in zip(st.container(key="griglia_stat").columns(3), contatori):
            with colonna.container(key=f"card_stat_{chiave}"):
                st.markdown(f"<div class='box-label'>{nome}</div><div class='stat-num'>{valore}</div>",
                            unsafe_allow_html=True)

        with card("list"):
            etichetta("All Digital Twins")
            c_cerca, c_stato = st.columns([2, 1])
            testo = c_cerca.text_input("Search", placeholder="name, owner or category",
                                       label_visibility="collapsed").strip().lower()
            filtro = c_stato.selectbox("State", ["All", "running", "starting", "stopped", "missing", "unknown"],
                                       label_visibility="collapsed")
            scelti = [
                d for d in dts
                if (filtro == "All" or d.get("state") == filtro)
                and (not testo or testo in " ".join(
                    str(d.get(k) or "") for k in ("dt_name", "owner_name", "owner_email", "category")).lower())
            ]
            if not scelti:
                st.markdown("<span class='muted'>No Digital Twins found.</span>", unsafe_allow_html=True)

            for dt in sorted(scelti, key=lambda d: d.get("created_at") or "", reverse=True):
                dt_id = dt["dt_id"]
                stato = dt.get("state", "unknown")
                with st.container(key=f"row_{dt_id}"):
                    c_testo, c_bottoni = st.columns([3, 1.4], vertical_alignment="center")
                    c_avvio, c_del = c_bottoni.container(key=f"bottoni_{dt['dt_id']}").columns(2)
                    c_testo.markdown(
                        f"<b>{dt.get('dt_name')}</b>{badge(stato, COLORI.get(stato, ''))}"
                        f"{badge(dt.get('visibility', 'private'), 'on' if dt.get('visibility') == 'public' else '')}"
                        f"<div class='reason'>{dt.get('owner_name') or '-'} ({dt.get('owner_email') or '-'}) · "
                        f"{dt.get('category') or '-'} · {len(dt.get('drs', []))} DR · "
                        f"{len(dt.get('services', []))} services · created {dt.get('created_at') or '-'}</div>",
                        unsafe_allow_html=True,
                    )
                    if stato == "stopped":
                        if c_avvio.button("Start", key=f"start_{dt_id}", use_container_width=True):
                            azione("POST", f"/api/dt/{dt_id}/start", "Digital Twin started")
                    elif c_avvio.button("Stop", key=f"stop_{dt_id}", use_container_width=True):
                        azione("POST", f"/api/dt/{dt_id}/stop", "Digital Twin stopped")
                    if c_del.button("Delete", key=f"del_{dt_id}", use_container_width=True):
                        st.session_state["dt_da_cancellare"] = dt_id
                        st.rerun()

                    if st.session_state.get("dt_da_cancellare") == dt_id:
                        st.warning("The DT, its database and its data will be deleted. Confirm?")
                        k1, k2, _ = st.columns([1, 1, 5])
                        if k1.button("Delete", type="primary", key=f"conf_{dt_id}"):
                            azione("DELETE", f"/api/dt/{dt_id}", "Digital Twin deleted")
                        if k2.button("Cancel", key=f"ann_{dt_id}"):
                            st.session_state.pop("dt_da_cancellare")
                            st.rerun()

                    with st.expander("Details"):
                        c1, c2 = st.columns(2)
                        c1.write(f"**ID DT:** `{dt_id}`")
                        c1.write(f"**Location:** {dt.get('location') or '-'}")
                        c1.write(f"**Description:** {dt.get('description') or '-'}")
                        c2.write(f"**Address:** `{dt.get('address')}`")
                        c2.write(f"**Namespace / Pod:** `{dt.get('namespace')}` / `{dt.get('pod_name')}`")
                        st.write("**Digital Replicas:** " + (", ".join(
                            f"{d.get('dr_name')} (`{d.get('dr_id')}`)" for d in dt.get("drs", [])) or "-"))
                        st.write("**Services:** " + (", ".join(
                            f"{s.get('name')} ({s.get('service_id')})" for s in dt.get("services", [])) or "-"))

    aggiorna()
