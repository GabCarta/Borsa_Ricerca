"""Pagina per la registrazione di una DR (layout "New Digital Replica")"""

import streamlit as st
import requests
from indirizzi import AUTH_URL, DR_REG_URL
from layout import pagina_utente
import uuid
import os

st.set_page_config(
    page_title="New Digital Replica", layout="wide", initial_sidebar_state="collapsed"
)

# login management
if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.switch_page("welcome_page.py")


MQTT_BROKER = "broker.mqttdashboard.com"
MQTT_PORT = 1883


# CSS solo di questa pagina: barra, menu e card stanno in layout.py
CSS_PAGINA = """
/* lista parametri scorrevole, righe separate da una linea tratteggiata */
.st-key-param_list {gap: 0;}
[class*="st-key-row_"] {padding: .35rem 0;}
[class*="st-key-row_"] [data-testid="stMarkdown"] p {margin: 0;}
.unit {text-align: right; color: #6B7280; font-size: .9rem;}
"""


# to load parameter
def load_parameters():
    try:
        risposta = requests.get(f"{AUTH_URL}/api/parameters", timeout=5)
        if risposta.status_code == 200:
            return risposta.json()["parameters"]
        st.error(risposta.json().get("error", "Error loading the parameters"))
    except Exception as e:
        st.error(f"Error connecting to the server: {e}")
    return {}


def nome_pulito(nome):
    return nome.strip().replace(" ", "_")


# function to require new parameter at Admin
@st.dialog("Request new parameter")
def request_parameter(diz):
    st.caption(
        "The admin will review it. If approved it becomes available for every DR."
    )
    name = st.text_input("Parameter name", placeholder="e.g. VOC")
    unit = st.text_input("Unit", placeholder="e.g. ppb")
    tipo = st.selectbox("Type", ["float", "int", "string"])
    reason = st.text_area("Why do you need it?")

    if st.button("Send to admin", type="primary"):
        if not name.strip():
            st.warning("Insert the parameter name.")
        # Check to caresensitive caracter of parameter
        elif name.strip().lower() in [n.lower() for n in diz]:
            st.warning("This parameter is already in the list.")
        else:
            dati = {
                "name": name.strip(),
                "unit": unit.strip(),
                "type": tipo,
                "reason": reason.strip(),
                "email": st.session_state["user_email"],
            }
            try:
                risposta = requests.post(
                    f"{AUTH_URL}/api/request_parameter", json=dati, timeout=5
                )
                if risposta.status_code // 100 == 2:
                    st.toast("Request sent to the admin")
                    st.rerun()
                else:
                    st.error(
                        risposta.json().get(
                            "error", f"Request failed ({risposta.status_code})"
                        )
                    )
            except Exception as e:
                st.error(f"Error connecting to the server: {e}")


# pop-up of new DR created
@st.dialog("Digital Replica created")
def show_key(nome, chiave):
    st.success(f"**{nome}** is registered in the central system.")
    st.markdown("Your device key:")
    st.code(chiave, language="text")


# update list parameters with new parameter
diz = load_parameters()


with pagina_utente("pages/1_Registration.py", CSS_PAGINA):
    st.title("New Digital Replica")

    # card Details
    with st.container(key="card_details"):
        st.markdown("<div class='box-label'>Details</div>", unsafe_allow_html=True)
        dr_name = st.text_input("Name", placeholder="conditioner")
        description = st.text_input("Description", placeholder="Description")

    #  lista scorrevole con la rotella del mouse
    with st.container(key="card_params"):
        st.markdown(
            "<div class='box-label'>Parameters (from list)</div>",
            unsafe_allow_html=True,
        )
        with st.container(height=230, border=False, key="param_list"):
            for name, info in diz.items():

                c_check, c_unit = st.container(key=f"row_{name}").columns(
                    [8, 1], vertical_alignment="center"
                )
                c_check.checkbox(name, key=f"param_{name}")
                c_unit.markdown(
                    f"<div class='unit'>{info['unit'] or ''}</div>",
                    unsafe_allow_html=True,
                )

        if st.button("Request new parameter"):
            request_parameter(diz)

    # return list ofchosen parameter
    parametri_selezionati = [n for n in diz if st.session_state.get(f"param_{n}")]

    # button to cancel or to send a request
    b_cancel, b_create, _ = st.columns([1, 1.3, 6])
    cancel = b_cancel.button("Cancel", use_container_width=True)
    create = b_create.button(
        "Create DR", key="main_btn_create", use_container_width=True
    )

if cancel:
    st.switch_page("pages/1_My_DTs.py")


# send data
if create:
    if not dr_name.strip():
        st.toast("Insert a name for the Digital Replica.")
    elif not parametri_selezionati:
        st.toast("Select at least one parameter.")
    else:
        with st.spinner("Creating the Digital Replica."):
            dr_id = f"dr_{uuid.uuid4().hex[:8]}"  # generate a unique DR ID
            # collection e topic ricavati dal nome della DR
            col_name = nome_pulito(dr_name)
            topic = f"topic_{col_name}"

            # prepare payload to save into database
            valori_ammessi = {}
            for param in parametri_selezionati:
                valori_ammessi[param] = diz[param]["type"]

            payload_registrazione = {
                "Profile": {
                    "id": dr_id,
                    "name": dr_name.strip(),
                    "description": description.strip(),
                    "owner": st.session_state["user_email"],
                },
                "collections": {
                    col_name: {
                        "db_collection_name": col_name,
                        "required_fields": {"id": "string"},
                        "allowed_id": [col_name],
                        "allowed_values": valori_ammessi,
                    }
                },
                "brokers": {
                    "mqtt": {
                        "broker_address": MQTT_BROKER,
                        "port": MQTT_PORT,
                        "topic_subscribe": topic,
                    }
                },
                "database": {
                    "host": "mio-mongo",
                    "port": 27017,
                    "db_name": "Digital_Replica",
                },
            }

            API_URL = f"{DR_REG_URL}/api/registration"  # dr-registration, fuori dal cluster
            try:
                risposta = requests.post(API_URL, json=payload_registrazione)
                if risposta.status_code == 200:
                    show_key(dr_name.strip(), risposta.json().get("key"))
                elif risposta.status_code == 409:
                    st.toast("A Digital Replica with this name already exists.")
                else:
                    st.toast(f"Registration failed ({risposta.status_code})")
            except Exception as e:
                st.toast(f"Error connecting to the registration server: {e}")
