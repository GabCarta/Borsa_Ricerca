"""
Login che resiste al ricaricamento della pagina (F5).
Streamlit perde st.session_state quando si ricarica il browser: per questo, dopo il login,
il token firmato da Authentication viene salvato in un cookie del browser. Al ricaricamento
app.py chiama ripristina(), che rilegge il cookie, chiede ad Authentication chi e' l'utente
(/api/me) e rimette in sessione nome, email, ruolo e token. Al Log out il cookie viene cancellato.
"""

import json

import requests
import streamlit as st
import streamlit.components.v1 as components

from indirizzi import AUTH_URL

COOKIE = "dt_session"
DURATA = 12 * 3600  # come TOKEN_HOURS di Authentication: dopo il token scade comunque


# il cookie lo scrive un pezzetto di JavaScript nella pagina; sta nella sidebar, che e' nascosta
def _cookie(valore, durata):
    js = (
        f"window.parent.document.cookie = {json.dumps(COOKIE)} + '=' + {json.dumps(valore)} "
        f"+ '; path=/; max-age={durata}; SameSite=Strict';"
    )
    with st.sidebar:
        components.html(f"<script>{js}</script>", height=0)


def ripristina():
    ss = st.session_state
    if ss.get("logged_in"):
        # appena fatto il login: salvo il token nel cookie (una volta per sessione)
        if ss.get("token") and not ss.get("cookie_salvato"):
            _cookie(ss["token"], DURATA)
            ss["cookie_salvato"] = True
        return
    if ss.get("uscito"):
        # dopo il Log out tolgo il cookie, se no al prossimo F5 si rientra da soli
        if not ss.get("cookie_tolto"):
            _cookie("", 0)
            ss["cookie_tolto"] = True
        return

    token = st.context.cookies.get(COOKIE)
    if not token:
        return
    try:
        r = requests.get(f"{AUTH_URL}/api/me", headers={"Authorization": f"Bearer {token}"}, timeout=5)
    except Exception:
        return  # Authentication non risponde: si fa il login normale
    if r.status_code != 200:
        _cookie("", 0)  # token scaduto o utente non piu' attivo
        return
    utente = r.json()
    ss["logged_in"] = True
    ss["user_name"] = utente.get("name")
    ss["user_email"] = utente.get("email")
    ss["user_role"] = utente.get("role", "user")
    ss["user_id"] = utente.get("user_id")
    ss["token"] = token
    ss["cookie_salvato"] = True


def esci():
    """Log out: svuota la sessione e segna che il cookie va cancellato"""
    st.session_state.clear()
    st.session_state["uscito"] = True
