"""Pagina My DTs: elenco dei Digital Twin dell'utente, con avvio, stop, visibilita' e cancellazione"""

import streamlit as st

st.set_page_config(page_title="My DTs", layout="wide", initial_sidebar_state="collapsed")

from indirizzi import errore, factory, nome_input, user_dts
from layout import AGGIORNA, badge, card, etichetta, intro, pagina_utente

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.switch_page("welcome_page.py")

user_email = st.session_state["user_email"]

# colore della pastiglia per ogni stato del pod
COLORI = {"running": "ok", "starting": "warn", "stopped": "", "missing": "err", "unknown": ""}


def azione(metodo, percorso, messaggio, **kwargs):
    try:
        r = factory(metodo, percorso, **kwargs)
        if r.status_code == 200:
            st.toast(messaggio)
            st.rerun()
        else:
            st.error(f"Error: {errore(r)}")
    except Exception as e:
        st.error(f"Error connecting to DT_factory: {e}")


with pagina_utente("pages/1_My_DTs.py"):
    c_titolo, c_nuovo = st.columns([5, 1.3], vertical_alignment="bottom")
    c_titolo.title("My Digital Twins")
    if c_nuovo.button("New Digital Twin", key="main_btn_new", use_container_width=True):
        st.switch_page("pages/1_Create_DT.py")

    # messaggio lasciato da Create DT (es. copie di DR create)
    messaggio = st.session_state.pop("msg_my_dts", None)
    if messaggio:
        st.success(messaggio)

    # si ridisegna da solo ogni AGGIORNA secondi, senza ricaricare la pagina
    @st.fragment(run_every=AGGIORNA)
    def aggiorna():
        try:
            dts = user_dts(state=True)  # con lo stato reale letto da K3s
        except Exception:
            st.error("Error connecting to DT_factory for reading DTs.")
            st.stop()

        if not dts:
            with card("empty"):
                etichetta("No Digital Twins")
                st.markdown(
                    "<p class='muted'>You have not assembled any Digital Twins yet. "
                    "Go to 'Create DT' to build one!</p>",
                    unsafe_allow_html=True,
                )
                if st.button("Create a Digital Twin", key="main_btn_empty"):
                    st.switch_page("pages/1_Create_DT.py")
            st.stop()

        intro(f"{len(dts)} Digital Twin(s). Open one to see its replicas and services.")

        for dt in dts:
            drs = dt.get("drs", [])
            services = dt.get("services", [])
            stato = dt.get("state", "unknown")
            pubblico = dt.get("visibility") == "public"
            with card(f"dt_{dt['dt_id']}"):
                etichetta(f"{dt.get('category') or 'Digital Twin'} · {dt.get('visibility', 'private')}")
                st.markdown(
                    f"### {dt.get('dt_name')} {badge(stato, COLORI.get(stato, ''))}",
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f"<p class='muted'>{len(drs)} DR · {len(services)} services · "
                    f"{dt.get('location') or 'no location'} · created {dt.get('created_at') or '-'}</p>",
                    unsafe_allow_html=True,
                )
                if dt.get("description"):
                    st.write(dt["description"])

                with st.expander("Details"):
                    c1, c2 = st.columns(2)
                    c1.write(f"**ID DT:** `{dt.get('dt_id')}`")
                    c1.write(f"**Category:** {dt.get('category') or '-'}")
                    c1.write(f"**Visibility:** {dt.get('visibility', 'private')}")
                    c1.write(f"**Location:** {dt.get('location') or '-'}")
                    c2.write(f"**Address:** `{dt.get('address')}`")
                    c2.write(f"**Namespace / Pod:** `{dt.get('namespace')}` / `{dt.get('pod_name')}`")
                    c2.write(f"**Created:** {dt.get('created_at') or '-'}")

                    st.write("**Digital Replicas:**")
                    for dr in drs:
                        st.write(f"- {dr.get('dr_name')} (`{dr.get('dr_id')}`): `{dr.get('url')}`")

                    st.write("**Services:**")
                    for srv in services:
                        ingressi = ", ".join(nome_input(x) for x in srv.get("inputs", []))
                        st.write(f"- {srv.get('name')} (`{srv.get('instance_id')}`, {srv.get('service_id')}) on {ingressi or 'no inputs'}")

                b1, b2, b3, b4, b5 = st.container(key=f"bottoni_{dt['dt_id']}").columns(5)
                if stato == "stopped":
                    if b1.button("Start", key=f"start_{dt['dt_id']}", use_container_width=True):
                        azione("POST", f"/api/dt/{dt['dt_id']}/start", "Digital Twin started")
                elif b1.button("Stop", key=f"stop_{dt['dt_id']}", use_container_width=True):
                    azione("POST", f"/api/dt/{dt['dt_id']}/stop", "Digital Twin stopped")
                if b2.button("Services", key=f"srv_{dt['dt_id']}", use_container_width=True):
                    st.session_state["dt_attivo"] = dt
                    st.switch_page("pages/2_Service.py")
                # visibilita': privato = lo vedi solo tu, pubblico = compare in "Public DTs" per tutti
                if b3.button(
                    "Make private" if pubblico else "Make public",
                    key=f"vis_{dt['dt_id']}",
                    use_container_width=True,
                    help="Private: only you can see it. Public: every user sees it in 'Public DTs'.",
                ):
                    azione(
                        "PUT",
                        f"/api/dt/{dt['dt_id']}/visibility",
                        "Digital Twin is now " + ("private" if pubblico else "public"),
                        json={"visibility": "private" if pubblico else "public"},
                    )
                # apre le pagine Test DT (Send / Set / Get Data) con questo DT e la sua prima DR gia' scelti
                if b4.button("Management DT", key=f"main_btn_gestione_{dt['dt_id']}", use_container_width=True,
                             disabled=not drs,
                             help="Send, set and read the data of the DRs of this DT" if drs
                             else "This DT has no Digital Replicas to test"):
                    st.session_state["dt_attivo"] = dt
                    st.session_state["dr_attiva"] = drs[0].get("dr_id") if drs else None
                    st.switch_page("pages/3_Send_Data.py")
                # cancellazione in due passi, per non cancellare per sbaglio
                if st.session_state.get("da_cancellare") == dt["dt_id"]:
                    st.warning("The DT, its database and its data will be deleted. Confirm?")
                    k1, k2, _ = st.columns([1, 1, 4])
                    if k1.button("Delete", type="primary", key=f"conf_{dt['dt_id']}"):
                        st.session_state.pop("da_cancellare")
                        azione("DELETE", f"/api/dt/{dt['dt_id']}", "Digital Twin deleted")
                    if k2.button("Cancel", key=f"ann_{dt['dt_id']}"):
                        st.session_state.pop("da_cancellare")
                        st.rerun()
                elif b5.button("Delete", key=f"del_{dt['dt_id']}", use_container_width=True):
                    st.session_state["da_cancellare"] = dt["dt_id"]
                    st.rerun()

    aggiorna()
