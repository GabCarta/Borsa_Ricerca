"""Pagina Service monitor: stato, output e log dei servizi che girano nei Digital Twin"""

import streamlit as st

st.set_page_config(page_title="Service monitor", layout="wide", initial_sidebar_state="collapsed")

from indirizzi import errore, factory, nome_input, user_dts
from layout import AGGIORNA, card, etichetta, intro, pagina_utente

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.switch_page("welcome_page.py")

user_email = st.session_state["user_email"]

with pagina_utente("pages/2_Service.py"):
    st.title("Service monitor")
    intro(
        "Each service runs by itself inside its Digital Twin, on the inputs chosen at creation. "
        "Here you can see its state, start or stop it, and read its output and logs."
    )

    try:
        dts = [dt for dt in user_dts() if dt.get("services")]
    except Exception as e:
        st.error(f"Error connecting to DT_factory: {e}")
        st.stop()
    if not dts:
        st.info("You have no Digital Twins with services yet.")
        if st.button("Create a Digital Twin", key="main_btn_empty"):
            st.switch_page("pages/1_Create_DT.py")
        st.stop()

    with card("choose"):
        etichetta("1 · Choose the service")
        c1, c2 = st.columns(2)
        opzioni_dt = {f"{dt.get('dt_name')} ({dt.get('dt_id')})": dt for dt in dts}
        nomi = list(opzioni_dt.keys())
        attivo = (st.session_state.get("dt_attivo") or {}).get("dt_id")
        indice = next((i for i, n in enumerate(nomi) if opzioni_dt[n]["dt_id"] == attivo), 0)
        dt = opzioni_dt[c1.selectbox("Digital Twin", nomi, index=indice)]
        opzioni_srv = {f"{s.get('name')} ({s.get('instance_id')})": s for s in dt["services"]}
        srv = opzioni_srv[c2.selectbox("Service", list(opzioni_srv.keys()))]

    base = f"/api/dt/{dt['dt_id']}/service/{srv['instance_id']}"


    def chiama(metodo, azione, **kwargs):
        try:
            r = factory(metodo, f"{base}/{azione}", **kwargs)
        except Exception as e:
            st.error(f"Error connecting to DT_factory: {e}")
            return None
        if r.status_code != 200:
            st.error(f"{azione}: {errore(r)}")
            return None
        return r.json()


    # si ridisegna da solo ogni AGGIORNA secondi, senza ricaricare la pagina
    @st.fragment(run_every=AGGIORNA)
    def aggiorna():
        with card("state"):
            etichetta("2 · State")
            stato = chiama("GET", "status")
            if stato:
                c1, c2, c3 = st.columns(3)
                c1.metric("Loop", "running" if stato.get("running") else "stopped")
                c2.metric("Cycles", stato.get("cycles", 0))
                c3.metric("Last run", stato.get("last_run") or "-")
                if stato.get("last_error"):
                    st.warning(f"Last error: {stato['last_error']}")
                st.write("**Inputs:** " + (", ".join(nome_input(x) for x in stato.get("inputs", [])) or "none"))
                # input dai DT pubblici: DT fermo, tornato privato, broker irraggiungibile...
                for dr_id, problema in (stato.get("public_input_errors") or {}).items():
                    st.warning(f"Public input {dr_id}: {problema}")
                st.write("**Parameters:** " + ", ".join(f"{k}={v}" for k, v in stato.get("params", {}).items())
                         + f", interval={stato.get('interval')}s")
                b1, b2, b3, _ = st.columns([1, 1, 1, 3])
                if b1.button("Start", disabled=bool(stato.get("running"))):
                    chiama("POST", "start")
                    st.rerun()
                if b2.button("Stop", disabled=not stato.get("running")):
                    chiama("POST", "stop")
                    st.rerun()
                if b3.button("Refresh", key="main_btn_refresh"):
                    st.rerun()
            else:
                st.info("The service is not reachable: check that the Digital Twin is running (My DTs).")

        with card("output"):
            etichetta("3 · Output")
            limit = st.slider("How many results", min_value=1, max_value=100, value=20)
            uscita = chiama("GET", "output", params={"limit": limit})
            risultati = (uscita or {}).get("results", [])
            if not risultati:
                st.info("No results yet: the service saves one every few seconds, try Refresh.")
            else:
                ultimo = risultati[0]  # il piu' recente
                st.write(f"**Last result** ({ultimo.get('time')})")
                st.json(ultimo.get("result"))
                st.write("**History**")
                st.dataframe(
                    [
                        {"time": x.get("time"), **{f"{k}": str(v) for k, v in x["result"].items()}}
                        for x in risultati
                    ],
                    use_container_width=True,
                )

        with card("logs"):
            etichetta("4 · Logs")
            righe = chiama("GET", "logs", params={"lines": 100})
            if righe:
                st.code("\n".join(righe.get("logs", [])) or "(empty)", language=None)

    aggiorna()
