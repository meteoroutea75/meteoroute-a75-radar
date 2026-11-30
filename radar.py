
import os
import requests
from pathlib import Path
from datetime import datetime, timezone

# Configuration API Météo-France
API_KEY = os.environ.get("METEOFRANCE_RADAR_API_KEY")

URL = (
    "https://public-api.meteofrance.fr"
    "/public/DPPaquetRadar/v1/mosaique/paquet"
)

if not API_KEY:
    raise RuntimeError("Clé API Météo-France absente.")

headers = {
    "apikey": API_KEY
}

print("Connexion à Météo-France...")

response = requests.get(
    URL,
    headers=headers,
    timeout=120
)

print("Statut HTTP :", response.status_code)

response.raise_for_status()

# Vérification du format gzip
if not response.content.startswith(b"\x1f\x8b"):
    raise RuntimeError("Le fichier reçu n'est pas une archive gzip.")

# Création du dossier de stockage
dossier = Path("radar")
dossier.mkdir(exist_ok=True)

date = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

fichier = dossier / f"radar_{date}.tar.gz"
fichier.write_bytes(response.content)

print("Téléchargement réussi !")
print("Fichier :", fichier)
print("Taille :", fichier.stat().st_size, "octets")
