"""
Stile comune delle pagine utente: barra in alto, menu a sinistra e area centrale con le card.
E' lo stesso stile della welcome page, di "New Digital Replica" e del pannello admin,
scritto una volta sola qui per non ripetere il CSS in ogni pagina.

Uso in una pagina:
    st.set_page_config(page_title="...", layout="wide", initial_sidebar_state="collapsed")
    from layout import pagina_utente, card, etichetta
    with pagina_utente("pages/2_Service.py"):
        st.title("Services")
        with card("state"):
            etichetta("State")
            ...
"""

import os

import streamlit as st

from sessione import esci

HOME = "welcome_page.py"
ACCENT = "#4F46E5"  # indaco, lo stesso primaryColor di .streamlit/config.toml
BORDER = "#E5E7EB"  # bordi di card e menu
# ogni quanto le pagine con dati che cambiano (stato dei DT, richieste, ...) si aggiornano da sole
AGGIORNA = "15s"

# menu delle pagine utente: (file, etichetta). None = riga con il titolo di una sezione
MENU_UTENTE = [
    ("pages/1_My_DTs.py", "My DTs"),
    ("pages/1_Create_DT.py", "Create DT"),
    ("pages/5_Public_DTs.py", "Public DTs"),
    (None, "Digital Replicas"),
    ("pages/1_Registration.py", "New Digital Replica"),
    ("pages/3_Ricerca_DR_associate.py", "My Digital Replicas"),
    ("pages/4_Gestione_Chiavi.py", "DR keys"),
    (None, "Services"),
    ("pages/2_Service.py", "Service monitor"),
    ("pages/6_Request_service.py", "Request service"),
    (None, "Test DT"),
    ("pages/3_Send_Data.py", "Send Data (HTTP)"),
    ("pages/2_Set_Data.py", "Set Data (MQTT)"),
    ("pages/4_Get_Data.py", "Get Data"),
]

# ogni graffa del CSS e' doppia perche' sta in una f-string; {ACCENT} e {BORDER} sono variabili
CSS = f"""
<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stExpandSidebarButton"] {{display: none;}}
header[data-testid="stHeader"] {{display: none;}}
.block-container {{max-width: 100%; padding: 0 0 1rem 0;}}

/* barra superiore */
.st-key-topbar {{margin-top: -1rem; background: #FFFFFF; border-bottom: 1px solid {BORDER}; padding: .6rem 1.6rem;
                 box-shadow: 0 1px 8px rgba(17, 24, 39, .04);}}
.st-key-topbar .stMarkdown, .st-key-topbar .stMarkdown *,
[class*="st-key-row_"] .stMarkdown, [class*="st-key-row_"] .stMarkdown * {{margin: 0 !important;}}
.brand {{font-weight: 700; font-size: 1.15rem; color: #111827;}}
.brand span {{color: {ACCENT};}}
.user-box {{display: flex; align-items: center; justify-content: flex-end; gap: .5rem;
            color: #4B5563; font-size: .9rem;}}
.avatar {{display: inline-flex; width: 30px; height: 30px; border-radius: 50%; align-items: center;
          justify-content: center; background: #EEF2FF; color: {ACCENT}; font-weight: 700; font-size: .85rem;}}
.st-key-logout_btn button {{min-height: 32px; padding: .2rem .8rem; border-radius: 8px;
                            border: 1px solid {BORDER}; background: #FFFFFF; color: #374151; font-size: .85rem;}}
.st-key-logout_btn button:hover {{border-color: #FCA5A5; background: #FEF2F2; color: #B91C1C;}}
.st-key-logout_btn button:focus:not(:active) {{border-color: {BORDER}; color: #374151;}}

/* menu a sinistra: voci in riquadri, Logs e Profile in fondo */
.st-key-nav {{min-height: calc(100vh - 70px); border-right: 1px solid {BORDER}; background: #F8F9FC;
              padding: 1rem .9rem; justify-content: space-between;}}
.st-key-nav .stElementContainer, .st-key-nav [data-testid="stPageLink-NavLink"] {{width: 100% !important;}}
.st-key-nav [data-testid="stPageLink"] a {{border: 1px solid {BORDER}; border-radius: 10px; background: #FFFFFF;
                                           padding: .45rem .8rem;}}
.st-key-nav_active [data-testid="stPageLink"] a {{border: 1.5px solid {ACCENT}; background: #EEF2FF;}}
.st-key-nav_active [data-testid="stPageLink"] a p {{font-weight: 600; color: {ACCENT};}}
.nav-label {{color: #9CA3AF; font-size: .72rem; text-transform: uppercase; letter-spacing: .06em;
             padding: .7rem 0 .15rem .2rem;}}

/* area centrale */
.st-key-main {{padding: 1.2rem 2rem 0 1rem; max-width: 1100px;}}
.st-key-main h1 {{font-size: 1.6rem; padding: 0 0 .4rem 0;}}
.st-key-main h3 {{font-size: 1.05rem; font-weight: 600; color: #1F2937;}}

/* card: stesso stile delle card Details/Parameters della DR */
[class*="st-key-card_"] {{border: 1px solid {BORDER}; border-radius: 14px; padding: 1rem 1.2rem;
    background: #FFFFFF; box-shadow: 0 2px 12px rgba(17, 24, 39, .05);}}
.box-label {{color: #6B7280; font-size: .78rem; text-transform: uppercase; letter-spacing: .05em;}}
.muted {{color: #6B7280; font-size: .9rem;}}
.stat-num {{font-size: 2rem; font-weight: 700; color: #111827; line-height: 1.2;}}
.intro {{color: #6B7280; margin-top: -.4rem;}}
.st-key-main [data-testid="stMetricValue"] {{font-size: 1.5rem; font-weight: 700; color: #111827;}}

/* righe di un elenco dentro una card, separate da una linea tratteggiata */
[class*="st-key-list_"] {{gap: 0;}}
[class*="st-key-row_"] {{border-bottom: 1px dashed {BORDER}; padding: .45rem 0;}}

/* pastiglie di stato (running, pending, ...) */
.badge {{display: inline-block; padding: .05rem .55rem; border-radius: 999px; font-size: .78rem;
         font-weight: 600; background: #F3F4F6; color: #6B7280; margin-left: .4rem; vertical-align: middle;}}
.badge.on {{background: #EEF2FF; color: {ACCENT};}}
.badge.ok {{background: #ECFDF5; color: #047857;}}
.badge.warn {{background: #FFFBEB; color: #B45309;}}
.badge.err {{background: #FEF2F2; color: #B91C1C;}}

/* riquadri dentro le card (espansori e tabelle) con gli stessi bordi tondi */
.st-key-main [data-testid="stExpander"] details {{border: 1px solid {BORDER}; border-radius: 10px;}}

/* pulsante principale di una pagina, come "Create DR" */
[class*="st-key-main_btn"] button {{background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600;}}
[class*="st-key-main_btn"] button:hover {{filter: brightness(1.1); color: white; border-color: {ACCENT};}}
</style>
"""


def etichetta(testo):
    """Piccola scritta grigia maiuscola in cima a una card (es. DETAILS)"""
    st.markdown(f"<div class='box-label'>{testo}</div>", unsafe_allow_html=True)


def intro(testo):
    """Riga grigia di spiegazione sotto il titolo della pagina"""
    st.markdown(f"<p class='intro'>{testo}</p>", unsafe_allow_html=True)


def badge(testo, tipo=""):
    """Pastiglia colorata: tipo = '', 'on', 'ok', 'warn' o 'err'"""
    return f"<span class='badge {tipo}'>{testo}</span>"


def card(nome):
    """Riquadro bianco con bordo e ombra; nome deve essere unico nella pagina"""
    return st.container(key=f"card_{nome}")


def _menu(attiva):
    with st.container(key="nav"):
        # primo gruppo, in alto
        with st.container():
            for file, nome in MENU_UTENTE:
                if file is None:
                    st.markdown(f"<div class='nav-label'>{nome}</div>", unsafe_allow_html=True)
                elif file == attiva:
                    with st.container(key="nav_active"):
                        st.page_link(file, label=nome)
                else:
                    st.page_link(file, label=nome)
        # secondo gruppo, spinto in fondo dal CSS (justify-content: space-between)
        with st.container():
            st.divider()
            st.page_link(HOME, label="Logs", disabled=True)
            st.page_link(HOME, label="Profile", disabled=True)


def pagina_utente(attiva, css_extra=""):
    """Disegna barra in alto e menu; restituisce il contenitore dell'area centrale.
    css_extra: regole CSS solo di quella pagina (graffe singole, non e' una f-string)"""
    st.markdown(CSS.replace("</style>", css_extra + "\n</style>"), unsafe_allow_html=True)

    nome_utente = st.session_state.get("user_name") or "user"
    with st.container(key="topbar"):
        c_brand, c_user, c_logout = st.columns([8, 2, 0.9], vertical_alignment="center")
        c_brand.markdown("<div class='brand'><span>◆</span> DT Platform</div>", unsafe_allow_html=True)
        c_user.markdown(
            f"<div class='user-box'>{nome_utente}<span class='avatar'>{nome_utente[:1].upper()}</span></div>",
            unsafe_allow_html=True,
        )
        if c_logout.button("Log out", key="logout_btn"):
            esci()  # svuota la sessione e cancella il cookie del login
            st.switch_page(HOME)

    col_nav, col_main = st.columns([1, 5], gap="small")
    with col_nav:
        _menu(attiva)
    return col_main.container(key="main")


# ---------------- pannello admin ----------------

MENU_ADMIN = [
    ("Admin_panel/1_Overview.py", "Overview"),
    ("Admin_panel/2_User.py", "Users"),
    ("Admin_panel/3_Digital_Twin.py", "Digital Twins"),
    ("Admin_panel/4_DR_Parameters.py", "DR parameters"),
    ("Admin_panel/5_Parameter_requests.py", "Parameter requests"),
    ("Admin_panel/6_Service_review.py", "Service review"),
    ("Admin_panel/7_Service_catalog.py", "Service catalog"),
]
MENU_ADMIN_FONDO = [("Admin_panel/8_Logs.py", "Logs"), ("Admin_panel/9_Profile.py", "Profile")]
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# st.page_link va in errore se il file non esiste: in quel caso la voce e' grigia
def _link(file, nome, attiva):
    if not os.path.exists(os.path.join(BASE_DIR, file)):
        st.page_link(attiva, label=nome, disabled=True)
    elif file == attiva:
        with st.container(key="nav_active"):
            st.page_link(file, label=nome)
    else:
        st.page_link(file, label=nome)


def pagina_admin(attiva, css_extra=""):
    """Come pagina_utente, con il menu del pannello admin; manda via chi non e' admin"""
    if not st.session_state.get("logged_in"):
        st.switch_page(HOME)
    if st.session_state.get("user_role") != "admin":
        st.switch_page("pages/1_My_DTs.py")
    st.markdown(CSS.replace("</style>", css_extra + "\n</style>"), unsafe_allow_html=True)

    nome_utente = st.session_state.get("user_name") or "admin"
    with st.container(key="topbar"):
        c_brand, c_user, c_logout = st.columns([8, 2, 0.9], vertical_alignment="center")
        c_brand.markdown("<div class='brand'><span>◆</span> DT Platform</div>", unsafe_allow_html=True)
        c_user.markdown(
            f"<div class='user-box'>{nome_utente}<span class='avatar'>{nome_utente[:1].upper()}</span></div>",
            unsafe_allow_html=True,
        )
        if c_logout.button("Log out", key="logout_btn"):
            esci()  # svuota la sessione e cancella il cookie del login
            st.switch_page(HOME)

    col_nav, col_main = st.columns([1, 5], gap="small")
    with col_nav:
        with st.container(key="nav"):
            with st.container():
                for file, nome in MENU_ADMIN:
                    _link(file, nome, attiva)
            with st.container():
                st.divider()
                for file, nome in MENU_ADMIN_FONDO:
                    _link(file, nome, attiva)
    return col_main.container(key="main")
