
import os
import re
import requests
import xml.etree.ElementTree as ET

from urllib.parse import quote
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="Eko AI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str


# =========================================================
# ACTUALITÉS
# =========================================================

def rechercher_actualites(question):
    url = (
        "https://news.google.com/rss/search?"
        f"q={quote(question)}&hl=fr&gl=FR&ceid=FR:fr"
    )

    try:
        reponse = requests.get(
            url,
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"}
        )
        reponse.raise_for_status()

        root = ET.fromstring(reponse.content)
        resultats = []

        for item in root.findall(".//item")[:8]:
            titre = item.findtext("title", "")
            lien = item.findtext("link", "")
            date = item.findtext("pubDate", "")

            if titre:
                resultats.append(
                    f"- {titre}\nDate : {date}\nSource : {lien}"
                )

        return "\n\n".join(resultats) if resultats else (
            "Aucune actualité récente trouvée."
        )

    except Exception as erreur:
        print("Erreur actualités :", erreur)
        return "Impossible de récupérer les actualités."


# =========================================================
# MÉTÉO
# =========================================================

def rechercher_meteo(ville):
    try:
        geo = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={
                "name": ville,
                "count": 1,
                "language": "fr",
                "format": "json"
            },
            timeout=10
        )
        geo.raise_for_status()

        resultats = geo.json().get("results", [])

        if not resultats:
            return None

        lieu = resultats[0]

        meteo = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lieu["latitude"],
                "longitude": lieu["longitude"],
                "current": (
                    "temperature_2m,"
                    "relative_humidity_2m,"
                    "apparent_temperature,"
                    "precipitation,"
                    "weather_code,"
                    "wind_speed_10m"
                ),
                "timezone": "auto"
            },
            timeout=10
        )
        meteo.raise_for_status()

        current = meteo.json()["current"]

        return {
            "ville": lieu["name"],
            "pays": lieu.get("country", ""),
            "temperature": current["temperature_2m"],
            "ressentie": current["apparent_temperature"],
            "humidite": current["relative_humidity_2m"],
            "pluie": current["precipitation"],
            "vent": current["wind_speed_10m"],
            "code_meteo": current["weather_code"]
        }

    except Exception as erreur:
        print("Erreur météo :", erreur)
        return None


def trouver_ville(question):
    correspondance = re.search(
        r"\b(?:à|a|sur|pour)\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\- ]*)",
        question,
        re.IGNORECASE
    )

    if correspondance:
        ville = correspondance.group(1).strip()
        ville = re.split(
            r"\b(?:dans|demain|aujourd'hui|ce soir|cette semaine)\b",
            ville,
            flags=re.IGNORECASE
        )[0].strip(" ?!.,")
        if ville:
            return ville

    return "Saint-Brieuc"


# =========================================================
# INTELLIGENCE ARTIFICIELLE GEMINI
# =========================================================

def demander_a_gemini(prompt):

    cle_api = os.getenv("GEMINI_API_KEY")

    if not cle_api:
        return "La clé API Gemini n'est pas configurée."

    url = "https://generativelanguage.googleapis.com/v1beta/interactions"

    try:
        reponse = requests.post(
            url,
            headers={
                "x-goog-api-key": cle_api,
                "Content-Type": "application/json"
            },
            json={
                "model": "gemini-3.5-flash-lite",
                "input": prompt,
                "generation_config": {
                    "temperature": 0.5,
                    "max_output_tokens": 300
                }
            },
            timeout=90
        )

        reponse.raise_for_status()
        donnees = reponse.json()

        texte = donnees.get("output_text", "")

        if not texte:
            for element in donnees.get("output", []):
                for contenu in element.get("content", []):
                    if contenu.get("type") == "text":
                        texte += contenu.get("text", "")

        return texte.strip() or "Je n'ai pas réussi à générer une réponse."

    except Exception as erreur:
        print("Erreur Gemini :", erreur)
        return "Eko rencontre un problème avec son intelligence artificielle."


# =========================================================
# PAGE PRINCIPALE
# =========================================================

@app.get("/")
def home():
    return {
        "name": "Eko AI",
        "status": "online"
    }


# =========================================================
# CHAT
# =========================================================

@app.post("/chat")
def chat(data: ChatRequest):

    question = data.message.strip()

    if not question:
        return {"response": "Écris-moi un message pour commencer."}

    question_min = question.lower()

    mots_meteo = [
        "météo", "meteo", "temps",
        "température", "temperature",
        "pluie", "vent", "soleil"
    ]

    demande_meteo = any(
        mot in question_min for mot in mots_meteo
    )

    if demande_meteo:

        ville = trouver_ville(question)
        meteo = rechercher_meteo(ville)

        if not meteo:
            return {
                "response": f"Je n'ai pas trouvé la météo de {ville}."
            }

        prompt = f"""
Tu es Eko AI, un assistant intelligent francophone.

L'utilisateur demande : {question}

Voici les données météo actuelles :

Ville : {meteo["ville"]}
Pays : {meteo["pays"]}
Température : {meteo["temperature"]} °C
Ressentie : {meteo["ressentie"]} °C
Humidité : {meteo["humidite"]} %
Précipitations : {meteo["pluie"]} mm
Vent : {meteo["vent"]} km/h
Code météo : {meteo["code_meteo"]}

Réponds en français, clairement et brièvement.
Utilise uniquement les données fournies.
N'invente aucune information.
"""

    else:

        informations = rechercher_actualites(question)

        prompt = f"""
Tu es Eko AI, un assistant intelligent francophone.

L'utilisateur demande : {question}

Informations récentes trouvées sur Internet :

{informations}

Réponds clairement, naturellement et brièvement.
Utilise les informations lorsqu'elles sont pertinentes.
Si elles ne suffisent pas, dis-le honnêtement.
Ne fabrique aucune information.
"""

    return {
        "response": demander_a_gemini(prompt)
    }
