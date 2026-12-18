"""Pagina Users: l'admin approva le registrazioni e gestisce gli utenti (sospende, riattiva, cancella)"""

import streamlit as st

st.set_page_config(page_title="Users", layout="wide", initial_sidebar_state="collapsed")

import requests
from indirizzi import AUTH_URL, errore, factory
from layout import AGGIORNA, badge, card, etichetta, intro, pagina_admin

THIS_PAGE = "Admin_panel/2_User.py"
COLORI = {"active": "ok", "pending": "warn", "rejected": "err", "suspended": ""}

# righe un po' piu' alte e pulsanti piccoli, come in Parameter requests
CSS_PAGINA = """
[class*="st-key-row_"] {padding: .55rem 0;}
.reason {color: #6B7280; font-size: .82rem;}
[class*="st-key-approve_"] button {border: 1.5px solid #374151; font-weight: 600;}
[class*="st-key-reject_"] button, [class*="st-key-del_"] button {color: #6B7280;}
[class*="st-key-role_"] button {color: #4F46E5;}
.dt-list {color: #4B5563; font-size: .82rem; margin-top: .15rem;}
"""


def admin_email():
    return st.session_state.get("user_email")


def carica_utenti():
    try:
        r = requests.get(f"{AUTH_URL}/api/admin/users", params={"email": admin_email()}, timeout=5)
        if r.status_code == 200:
            return r.json()["users"]
        st.error(errore(r))
    except Exception as e:
        st.error(f"Error connecting to the server: {e}")
    return None


# DT di tutti gli utenti, raggruppati per proprietario {user_id: [dt, ...]}
def carica_dt():
    try:
        r = factory("GET", "/api/user_dt", params={"all": 1})
        if r.status_code == 200:
            per_utente = {}
            for dt in r.json().get("dts", []):
                per_utente.setdefault(dt.get("owner_id"), []).append(dt)
            return per_utente
    except Exception:
        pass
    return None  # factory non raggiungibile: i DT non si mostrano


def cambia_ruolo(utente, ruolo):
    try:
        r = requests.post(
            f"{AUTH_URL}/api/admin/set_role",
            json={"email": admin_email(), "user_id": utente["user_id"], "role": ruolo},
            timeout=5,
        )
        messaggio = r.json().get("message") or errore(r)
    except Exception as e:
        messaggio = f"Error connecting to the server: {e}"
    fine(messaggio)


# il messaggio si mostra dopo il rerun, cosi' la lista e' gia' aggiornata
def fine(messaggio):
    st.session_state["msg_utenti"] = messaggio
    st.rerun()


def cambia_stato(utente, stato):
    try:
        r = requests.post(
            f"{AUTH_URL}/api/admin/review_user",
            json={"email": admin_email(), "user_id": utente["user_id"], "status": stato},
            timeout=5,
        )
        messaggio = r.json().get("message") or errore(r)
        # all'approvazione preparo subito il namespace dell'utente su K3s (se no si crea al primo DT)
        if r.status_code == 200 and stato == "active":
            try:
                factory("POST", "/api/namespace", json={"user_id": utente["user_id"], "email": utente["email"]})
            except Exception:
                pass
    except Exception as e:
        messaggio = f"Error connecting to the server: {e}"
    fine(messaggio)


# prima la factory cancella namespace e DT dell'utente, poi Authentication cancella l'utente
def cancella(utente):
    try:
        r = factory("DELETE", f"/api/namespace/{utente['user_id']}")
        if r.status_code != 200:
            fine(f"Digital Twins not deleted: {errore(r)}")
        r = requests.delete(
            f"{AUTH_URL}/api/admin/users/{utente['user_id']}", params={"email": admin_email()}, timeout=5
        )
        messaggio = r.json().get("message") or errore(r)
    except Exception as e:
        messaggio = f"Error connecting to the server: {e}"
    st.session_state.pop("utente_da_cancellare", None)
    fine(messaggio)


with pagina_admin(THIS_PAGE, CSS_PAGINA):
    st.title("Users")
    intro("Approve the registration requests and manage the accounts of the platform.")

    messaggio = st.session_state.pop("msg_utenti", None)
    if messaggio:
        st.toast(messaggio)

    # si ridisegna da solo ogni AGGIORNA secondi, senza ricaricare la pagina
    @st.fragment(run_every=AGGIORNA)
    def aggiorna():
        utenti = carica_utenti()
        if utenti is None:
            st.stop()
        in_attesa = [u for u in utenti if u["status"] == "pending"]
        dt_utenti = carica_dt()

        contatori = [
            ("total", "Users", len(utenti)),
            ("active", "Active", sum(u["status"] == "active" for u in utenti)),
            ("pending", "Waiting for approval", len(in_attesa)),
            ("admin", "Admins", sum(u.get("role") == "admin" for u in utenti)),
        ]
        for colonna, (chiave, nome, valore) in zip(st.container(key="griglia_stat").columns(4), contatori):
            with colonna.container(key=f"card_stat_{chiave}"):
                st.markdown(f"<div class='box-label'>{nome}</div><div class='stat-num'>{valore}</div>",
                            unsafe_allow_html=True)

        # ---------- richieste di registrazione ----------
        with card("pending"):
            etichetta("Registration requests")
            if not in_attesa:
                st.markdown("<span class='muted'>No pending requests.</span>", unsafe_allow_html=True)
            for u in in_attesa:
                with st.container(key=f"row_p_{u['user_id']}"):
                    c_testo, c_bottoni = st.columns([3, 1.4], vertical_alignment="center")
                    c_ok, c_no = c_bottoni.container(key=f"bottoni_p_{u['user_id']}").columns(2)
                    c_testo.markdown(
                        f"<b>{u['name']}</b> <span class='muted'>{u['email']} · {u.get('organization') or '-'} · "
                        f"{u['created_at']}</span><div class='reason'>{u.get('reason') or ''}</div>",
                        unsafe_allow_html=True,
                    )
                    if c_ok.button("Approve", key=f"approve_{u['user_id']}", use_container_width=True):
                        cambia_stato(u, "active")
                    if c_no.button("Reject", key=f"reject_{u['user_id']}", use_container_width=True):
                        cambia_stato(u, "rejected")

        # ---------- tutti gli utenti ----------
        with card("all"):
            etichetta("All users")
            c_cerca, c_stato = st.columns([2, 1])
            testo = c_cerca.text_input("Search", placeholder="name, email or organization",
                                       label_visibility="collapsed").strip().lower()
            filtro = c_stato.selectbox("Status", ["All", "active", "pending", "suspended", "rejected"],
                                       label_visibility="collapsed")
            scelti = [
                u for u in utenti
                if (filtro == "All" or u["status"] == filtro)
                and (not testo or testo in f"{u['name']} {u['email']} {u.get('organization') or ''}".lower())
            ]
            if not scelti:
                st.markdown("<span class='muted'>No users found.</span>", unsafe_allow_html=True)

            for u in scelti:
                uid = u["user_id"]
                admin = u.get("role") == "admin"
                # DT dell'utente: nome con lo stato (running / stopped)
                if dt_utenti is None:
                    riga_dt = "Digital Twins: DT_factory not responding"
                else:
                    suoi = dt_utenti.get(uid, [])
                    riga_dt = (f"{len(suoi)} DT: " + ", ".join(
                        f"{dt.get('dt_name')} ({dt.get('status', '-')})" for dt in suoi)) if suoi else "No Digital Twins"
                with st.container(key=f"row_u_{uid}"):
                    c_testo, c_bottoni = st.columns([3, 2], vertical_alignment="center")
                    c_testo.markdown(
                        f"<b>{u['name']}</b>{badge(u['status'], COLORI.get(u['status'], ''))}"
                        f"{badge('admin', 'on') if admin else ''}"
                        f"<div class='reason'>{u['email']} · {u.get('organization') or '-'} · "
                        f"{u['replicas']} DR · registered {u['created_at']}</div>"
                        f"<div class='dt-list'>{riga_dt}</div>",
                        unsafe_allow_html=True,
                    )
                    c_ruolo, c_azione, c_del = c_bottoni.container(key=f"bottoni_{uid}").columns(3)
                    # solo un utente attivo puo' diventare admin; vale dal suo prossimo login
                    if admin:
                        if c_ruolo.button("Remove admin", key=f"role_{uid}", use_container_width=True):
                            cambia_ruolo(u, "user")
                    elif c_ruolo.button("Make admin", key=f"role_{uid}", use_container_width=True,
                                        disabled=u["status"] != "active",
                                        help="The user gets the admin panel from their next login."):
                        cambia_ruolo(u, "admin")
                    if u["status"] == "active":
                        if c_azione.button("Suspend", key=f"susp_{uid}", use_container_width=True):
                            cambia_stato(u, "suspended")
                    elif c_azione.button("Activate", key=f"act_{uid}", use_container_width=True):
                        cambia_stato(u, "active")
                    if c_del.button("Delete", key=f"del_{uid}", use_container_width=True):
                        st.session_state["utente_da_cancellare"] = uid
                        st.rerun()

                    # cancellazione in due passi, per non cancellare per sbaglio
                    if st.session_state.get("utente_da_cancellare") == uid:
                        st.warning(f"{u['name']} and all their Digital Twins (namespace on K3s included) "
                                   "will be deleted. Confirm?")
                        k1, k2, _ = st.columns([1, 1, 5])
                        if k1.button("Delete", type="primary", key=f"conf_{uid}"):
                            cancella(u)
                        if k2.button("Cancel", key=f"ann_{uid}"):
                            st.session_state.pop("utente_da_cancellare")
                            st.rerun()

    aggiorna()
