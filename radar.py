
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

print("\n=== PRODUITS HDF5 V6.2 ===")
with tarfile.open(fichier, "r:gz") as archive:
    produits = {}
    for membre in sorted(archive.getmembers(), key=lambda m: m.name):
        if membre.isfile() and membre.name.endswith(".h5"):
            produits[Path(membre.name).name.split("_")[1]] = membre
    for code, membre in sorted(produits.items()):
        with h5py.File(io.BytesIO(archive.extractfile(membre).read()), "r") as hdf:
            print(code, membre.name)
            print("Source :", hdf["what"].attrs.get("source"))
            print("Dimensions :", hdf["dataset1/data1/data"].shape)
            print("Produit :", dict(hdf["dataset1/data1/what"].attrs))
print("=== FIN PRODUITS HDF5 ===")



# ==========================================
# METEO ROUTE A75 - RADAR V6.3
# Conversion HDF5 vers PNG transparent
# ==========================================

import json
import numpy as np
from PIL import Image
from pyproj import CRS, Transformer
from rasterio.transform import from_origin, array_bounds
from rasterio.warp import (
    calculate_default_transform,
    reproject,
    Resampling
)

print("\n=== GENERATION DES IMAGES RADAR ===")

sortie = Path("public/radar")
sortie.mkdir(parents=True, exist_ok=True)

seuils = [0.1, 0.2, 0.5, 1, 1.5, 2, 3, 5, 10, 20, 30, 50, 100, 200]

couleurs = [(180, 229, 255), (112, 191, 255), (40, 137, 237), (23, 73, 199), (0, 141, 128), (0, 201, 64), (0, 140, 37), (244, 230, 43), (255, 164, 38), (240, 68, 36), (189, 23, 70), (165, 43, 213), (241, 127, 255), (255, 255, 255)]

images = []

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

    for membre in selection:

        contenu = archive.extractfile(membre).read()

        with h5py.File(io.BytesIO(contenu), "r") as hdf:

            brut = hdf["dataset1/data1/data"][:]

            meta = hdf["dataset1/data1/what"].attrs
            geo = hdf["where"].attrs
            info = hdf["dataset1/what"].attrs

            gain = float(meta["gain"])
            offset = float(meta["offset"])
            nodata = float(meta["nodata"])
            undetect = float(meta["undetect"])

            # Conversion en intensite equivalente mm/h
            pluie = brut.astype(np.float32)
            pluie = (pluie * gain + offset) * 12

            pluie[brut == nodata] = -9999
            pluie[brut == undetect] = 0

            # Diagnostic de la sensibilite du radar
            print("\n=== DIAGNOSTIC RADAR V6.1 ===")
            print("Metadonnees :", dict(meta))
            print("Informations produit :", dict(info))
            print("Gain :", gain)
            print("Offset :", offset)
            print("Nodata :", nodata)
            print("Undetect :", undetect)
            valides = (brut != nodata) & (brut != undetect) & np.isfinite(pluie)
            positives = pluie[valides & (pluie > 0)]
            if positives.size:
                print("Intensite minimale positive :", float(np.min(positives)), "mm/h")
                print("Intensite maximale :", float(np.max(positives)), "mm/h")
                print("Pixels entre 0 et 0.05 mm/h :", np.count_nonzero(positives < 0.05))
                print("Pixels entre 0.05 et 0.1 mm/h :", np.count_nonzero((positives >= 0.05) & (positives < 0.1)))
                print("Pixels entre 0.1 et 0.5 mm/h :", np.count_nonzero((positives >= 0.1) & (positives < 0.5)))
                print("Pixels avec precipitation :", positives.size)
            else:
                print("Aucune precipitation positive.")
            print("=== FIN DIAGNOSTIC RADAR ===\n")

            # Projection originale Meteo-France
            projection = geo["projdef"].decode().strip()

            crs_source = CRS.from_proj4(projection)
            crs_cible = CRS.from_epsg(3857)

            transformer = Transformer.from_crs(
                "EPSG:4326",
                crs_source,
                always_xy=True
            )

            x_ul, y_ul = transformer.transform(
                float(geo["UL_lon"]),
                float(geo["UL_lat"])
            )

            largeur = int(geo["xsize"])
            hauteur = int(geo["ysize"])

            dx = float(geo["xscale"])
            dy = float(geo["yscale"])

            transform_source = from_origin(
                x_ul, y_ul, dx, dy
            )

            limites = array_bounds(
                hauteur,
                largeur,
                transform_source
            )

            # Verification des coins de la grille
            x_lr, y_lr = transformer.transform(
                float(geo["LR_lon"]),
                float(geo["LR_lat"])
            )

            if (
                abs(x_lr - limites[2]) > dx
                or abs(y_lr - limites[1]) > dy
            ):
                raise RuntimeError(
                    "Incoherence geographique de la grille"
                )

            # Reprojection Web Mercator
            transform_cible, w, h = (
                calculate_default_transform(
                    crs_source,
                    crs_cible,
                    largeur,
                    hauteur,
                    *limites
                )
            )

            resultat = np.full(
                (h, w),
                -9999,
                dtype=np.float32
            )

            reproject(
                source=pluie,
                destination=resultat,
                src_transform=transform_source,
                src_crs=crs_source,
                src_nodata=-9999,
                dst_transform=transform_cible,
                dst_crs=crs_cible,
                dst_nodata=-9999,
                resampling=Resampling.nearest
            )

            print("\n=== REPROJECTION V6.2 ===")
            print("Image :", membre.name)
            for etiquette, tableau in (("Avant", pluie), ("Apres", resultat)):
                valides = np.isfinite(tableau) & (tableau != -9999)
                print(etiquette, "dimensions :", tableau.shape)
                print(etiquette, "pixels valides :", np.count_nonzero(valides))
                print(etiquette, "pixels positifs :", np.count_nonzero(valides & (tableau > 0)))
                print(etiquette, "pixels visibles :", np.count_nonzero(valides & (tableau >= seuils[0])))
                if np.any(valides):
                    print(etiquette, "maximum mm/h :", float(np.max(tableau[valides])))
            print("=== FIN REPROJECTION ===")

            # Application des couleurs
            rgba = np.zeros(
                (h, w, 4),
                dtype=np.uint8
            )

            for seuil, couleur in zip(
                seuils, couleurs
            ):
                masque = resultat >= seuil
                rgba[masque] = (*couleur, 255)

            date = info["enddate"].decode()
            heure = info["endtime"].decode()

            nom = f"radar_{date}_{heure}_v63.png"

            Image.fromarray(rgba).save(
                sortie / nom,
                optimize=True
            )

            # Limites geographiques pour Leaflet
            west, south, east, north = array_bounds(
                h, w, transform_cible
            )

            inverse = Transformer.from_crs(
                "EPSG:3857",
                "EPSG:4326",
                always_xy=True
            )

            lon_min, lat_min = inverse.transform(
                west, south
            )

            lon_max, lat_max = inverse.transform(
                east, north
            )

            horodatage = datetime.strptime(
                date + heure,
                "%Y%m%d%H%M%S"
            ).replace(tzinfo=timezone.utc)

            images.append({
                "file": nom,
                "palette": "v63",
                "time": horodatage.isoformat(),
                "bounds": [
                    [lat_min, lon_min],
                    [lat_max, lon_max]
                ]
            })

            print("Image generee :", nom)
            print("Dimensions PNG :", w, "x", h)
            print("Intensite maximale :", float(
                np.max(resultat)
            ), "mm/h")
            print("Limites Leaflet :", images[-1]["bounds"])
            print("Taille PNG :", (
                sortie / nom
            ).stat().st_size, "octets")

# Creation de l'index JSON

index = {
    "source": "Meteo-France",
    "resolution_native_m": 500,
    "interval_minutes": 5,
    "unit": "mm/h",
    "images": images
}

(sortie / "index.json").write_text(
    json.dumps(index, indent=2),
    encoding="utf-8"
)

print("Nombre d'images generees :", len(images))
print("Index JSON genere avec succes")
print("=== FIN DE LA GENERATION RADAR ===")


# ==========================================
# METEO ROUTE A75 - HISTORIQUE RADAR 2H
# ==========================================

from datetime import timedelta

print("\n=== HISTORIQUE RADAR 2 HEURES ===")

BASE_URL = (
    "https://meteoroutea75.github.io/"
    "meteoroute-a75-radar/radar/"
)

index_path = sortie / "index.json"

index = json.loads(
    index_path.read_text(encoding="utf-8")
)

historique = {
    image["time"]: image
    for image in index["images"]
}

derniere_date = max(
    datetime.fromisoformat(image["time"])
    for image in index["images"]
)

date_limite = derniere_date - timedelta(hours=2)

# Recuperation de l'ancien historique

response = requests.get(
    BASE_URL + "index.json",
    timeout=30,
    headers={"Cache-Control": "no-cache"}
)

if response.status_code == 404:

    print("Aucun historique precedent.")

else:

    response.raise_for_status()

    ancien_index = response.json()

    for image in ancien_index["images"]:

        date_image = datetime.fromisoformat(
            image["time"]
        )

        if not date_limite <= date_image <= derniere_date:
            continue

        if image["time"] in historique:
            continue

        nom = image["file"]

        if Path(nom).name != nom or not nom.endswith(".png"):
            continue

        destination = sortie / nom

        ancienne_image = requests.get(
            BASE_URL + nom,
            timeout=30
        )

        ancienne_image.raise_for_status()

        if not ancienne_image.content.startswith(
            b"\x89PNG\r\n\x1a\n"
        ):
            raise RuntimeError("Image PNG invalide")

        destination.write_bytes(
            ancienne_image.content
        )

        historique[image["time"]] = image

        print("Image conservee :", nom)

# Classement chronologique

images_finales = sorted(
    historique.values(),
    key=lambda image: datetime.fromisoformat(
        image["time"]
    )
)

# Maximum 25 images sur deux heures

images_finales = images_finales[-25:]

fichiers_utiles = {
    image["file"]
    for image in images_finales
}

# Suppression des anciennes images

for fichier_png in sortie.glob("*.png"):

    if fichier_png.name not in fichiers_utiles:

        fichier_png.unlink()

        print("Image supprimee :", fichier_png.name)

# Mise a jour de l'index JSON

index["images"] = images_finales

index["history_minutes"] = 120

index["generated_at"] = datetime.now(
    timezone.utc
).isoformat()

index_path.write_text(
    json.dumps(index, indent=2),
    encoding="utf-8"
)

print("Nombre total d'images :", len(images_finales))
print("Premiere image :", images_finales[0]["time"])
print("Derniere image :", images_finales[-1]["time"])

print("=== FIN HISTORIQUE RADAR ===")