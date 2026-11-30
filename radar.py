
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


# Analyse du contenu de l'archive radar
import tarfile

print("\n=== ANALYSE DE L'ARCHIVE RADAR ===")

with tarfile.open(fichier, "r:gz") as archive:
    membres = archive.getmembers()

    print("Nombre total d'elements :", len(membres))

    fichiers_hdf5 = [
        m for m in membres
        if m.isfile()
        and m.name.lower().endswith((".h5", ".hdf5"))
    ]

    print("Nombre de fichiers HDF5 :", len(fichiers_hdf5))

    for membre in membres:
        if membre.isfile():
            print(membre.name, "-", membre.size, "octets")

print("=== FIN DE L'ANALYSE ===")


# Analyse scientifique du radar HDF5

import h5py
import io

print("\n=== METADONNEES DU RADAR ===")

with tarfile.open(fichier, "r:gz") as archive:

    selection = sorted(
        [
            m for m in archive.getmembers()
            if m.isfile()
            and Path(m.name).name.startswith("T_IPRN20_")
            and m.name.endswith(".h5")
        ],
        key=lambda m: m.name
    )

    if not selection:
        raise RuntimeError("Aucun fichier IPRN20 trouve.")

    print("Images radar disponibles :", len(selection))

    for membre in selection:
        print("Image :", membre.name)

    # Selection de l'image la plus recente
    dernier = selection[-1]

    print("\nImage selectionnee :", dernier.name)

    contenu = archive.extractfile(dernier).read()

    with h5py.File(io.BytesIO(contenu), "r") as hdf:

        print("\n--- ATTRIBUTS RACINE ---")

        for cle, valeur in hdf.attrs.items():
            print(cle, ":", valeur)

        def analyser(nom, objet):

            print("\nELEMENT :", nom)

            if isinstance(objet, h5py.Dataset):
                print("Dimensions :", objet.shape)
                print("Type :", objet.dtype)

            for cle, valeur in objet.attrs.items():
                print(cle, ":", valeur)

        hdf.visititems(analyser)

print("\n=== FIN DES METADONNEES ===")
