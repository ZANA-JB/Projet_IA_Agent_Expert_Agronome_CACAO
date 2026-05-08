import sys
import os
import json
import getpass
from pathlib import Path

try:
    import requests
except ImportError:
    print("Le module 'requests' est requis. Installe-le avec : python -m pip install requests")
    sys.exit(1)

BASE_URL = "http://127.0.0.1:8000"
LOGIN_URL = f"{BASE_URL}/api/auth/login"
FEEDBACKS_URL = f"{BASE_URL}/api/feedbacks/all"
GENERATE_REPORT_URL = f"{BASE_URL}/api/generate-report"
OUTPUT_FILE = Path("rapport_ouest.pdf")
EMAIL = "mamadou@gmail.com"
PASSWORD = os.environ.get("BACKEND_PASSWORD", "")
REGION = "ouest"


def log(message: str):
    print(f"[INFO] {message}")


def error(message: str):
    print(f"[ERROR] {message}")


def authenticate(email: str, password: str) -> str | None:
    log("Connexion au backend pour récupérer le token JWT...")
    if not password:
        password = getpass.getpass(prompt=f"Mot de passe pour {email}: ")
    data = {"username": email, "password": password}
    try:
        response = requests.post(LOGIN_URL, data=data, timeout=20)
    except Exception as exc:
        error(f"Échec de la connexion : {exc}")
        return None

    if response.status_code != 200:
        error(f"Authentification échouée ({response.status_code}) : {response.text}")
        return None

    try:
        token = response.json().get("access_token")
    except json.JSONDecodeError:
        error("Réponse non JSON reçue lors de l'authentification")
        return None

    if not token:
        error("Token JWT introuvable dans la réponse d'authentification")
        return None

    log("Authentification réussie.")
    return token


def list_feedbacks(token: str, region: str) -> list[dict]:
    log(f"Liste des feedbacks pour la région '{region}'...")
    headers = {"Authorization": f"Bearer {token}"}
    params = {"region": region, "limit": 50}
    try:
        response = requests.get(FEEDBACKS_URL, headers=headers, params=params, timeout=20)
    except Exception as exc:
        error(f"Erreur lors de la récupération des feedbacks : {exc}")
        return []

    if response.status_code != 200:
        error(f"Impossible de récupérer les feedbacks ({response.status_code}) : {response.text}")
        return []

    try:
        feedbacks = response.json()
    except json.JSONDecodeError:
        error("Réponse non JSON reçue pour la liste des feedbacks")
        return []

    log(f"{len(feedbacks)} feedback(s) trouvé(s) pour la région '{region}'.")
    return feedbacks


def select_feedback_id(feedbacks: list[dict]) -> str | None:
    if not feedbacks:
        error("Aucun feedback trouvé pour la région demandée.")
        return None

    for fb in feedbacks:
        fb_id = fb.get("id") or fb.get("_id")
        if fb_id:
            log(f"Feedback identifié : id={fb_id}, region={fb.get('region')}, categorie={fb.get('categorie_probleme')}")
            return str(fb_id)

    error("Aucun ID de feedback trouvé dans les résultats.")
    return None


def download_report(token: str, feedback_id: str, output_path: Path) -> bool:
    log(f"Génération et téléchargement du rapport PDF pour feedback_id={feedback_id}...")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {"feedback_id": feedback_id}
    try:
        response = requests.post(GENERATE_REPORT_URL, headers=headers, json=payload, timeout=60)
    except Exception as exc:
        error(f"Erreur lors de l'appel de génération du rapport : {exc}")
        return False

    if response.status_code != 200:
        error(f"Échec génération rapport ({response.status_code}) : {response.text}")
        return False

    content_type = response.headers.get("Content-Type", "")
    if "application/pdf" not in content_type.lower():
        error(f"Réponse inattendue : Content-Type={content_type}. Le corps peut contenir une erreur JSON.")
        try:
            error(f"Réponse serveur : {response.text}")
        except Exception:
            pass
        return False

    try:
        output_path.write_bytes(response.content)
        log(f"Rapport PDF téléchargé avec succès dans {output_path.resolve()}")
        return True
    except Exception as exc:
        error(f"Erreur lors de l'écriture du fichier PDF : {exc}")
        return False


if __name__ == "__main__":
    token = authenticate(EMAIL, PASSWORD)
    if not token:
        sys.exit(1)

    feedbacks = list_feedbacks(token, REGION)
    feedback_id = select_feedback_id(feedbacks)
    if not feedback_id:
        sys.exit(1)

    success = download_report(token, feedback_id, OUTPUT_FILE)
    sys.exit(0 if success else 1)
