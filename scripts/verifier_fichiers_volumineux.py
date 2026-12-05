"""Signale des fichiers suivis volumineux ou binaires, sans les supprimer."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SEUIL_DEFAUT_OCTETS = 10 * 1024 * 1024
_ECHANTILLON_BINAIRE = 8192


def _lister_index(racine: Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    resultat = subprocess.run(
        ["git", "ls-files", "--stage", "-z"],
        cwd=racine,
        capture_output=True,
        check=False,
    )
    if resultat.returncode != 0:
        raise RuntimeError("Impossible de lire l'index Git")
    fichiers: list[dict[str, str]] = []
    erreurs: list[dict[str, str]] = []
    for entree in resultat.stdout.split(b"\0"):
        if not entree:
            continue
        try:
            meta, chemin_brut = entree.split(b"\t", 1)
            mode, oid, etape = meta.decode("ascii").split()
        except (ValueError, UnicodeError):
            erreurs.append({"fichier": "(index)", "erreur": "Entrée Git illisible"})
            continue
        chemin = chemin_brut.decode("utf-8", errors="surrogateescape")
        if etape != "0":
            erreurs.append({"fichier": chemin, "erreur": "Conflit d'index, étape non fusionnée"})
            continue
        if mode == "160000":
            continue  # entrée de sous-module, pas un blob du dépôt courant
        fichiers.append({"fichier": chemin, "oid": oid, "mode": mode})
    return fichiers, erreurs


def _classifier_blobs(racine: Path, fichiers: list[dict[str, str]]) -> list[dict[str, Any]]:
    processus = subprocess.Popen(
        ["git", "cat-file", "--batch"],
        cwd=racine,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if processus.stdin is None or processus.stdout is None:
        raise RuntimeError("Flux Git indisponible")
    classes = []
    try:
        for fichier in fichiers:
            processus.stdin.write((fichier["oid"] + "\n").encode("ascii"))
            processus.stdin.flush()
            entete = processus.stdout.readline().decode("ascii", errors="replace").strip().split()
            if len(entete) != 3 or entete[1] != "blob":
                raise RuntimeError("Objet Git absent ou type inattendu")
            taille = int(entete[2])
            echantillon = processus.stdout.read(min(taille, _ECHANTILLON_BINAIRE))
            binaire = b"\0" in echantillon
            restant = taille - len(echantillon)
            while restant:
                morceau = processus.stdout.read(min(restant, 65536))
                if not morceau:
                    raise RuntimeError("Objet Git tronqué")
                restant -= len(morceau)
            separateur = processus.stdout.read(1)
            if separateur != b"\n":
                raise RuntimeError("Séparateur d'objet Git invalide")
            classes.append({**fichier, "taille_octets": taille, "binaire": binaire})
        processus.stdin.close()
        code = processus.wait(timeout=30)
        if code != 0:
            raise RuntimeError("Lecture des objets Git échouée")
        return classes
    except Exception:
        processus.kill()
        processus.wait()
        raise


def verifier_fichiers_volumineux(
    racine: str | Path | None = None,
    seuil_octets: int = SEUIL_DEFAUT_OCTETS,
) -> dict[str, Any]:
    """Mesure les blobs de l'index Git; le seuil est inclusif et configurable."""
    if isinstance(seuil_octets, bool) or not isinstance(seuil_octets, int) or seuil_octets < 1:
        return {"succes": False, "seuil_octets": seuil_octets, "fichiers": [], "erreurs": ["Seuil invalide"]}
    base = Path(racine).resolve() if racine is not None else Path(__file__).resolve().parents[1]
    try:
        indexes, erreurs = _lister_index(base)
        classes = _classifier_blobs(base, indexes)
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as exc:
        return {
            "succes": False,
            "seuil_octets": seuil_octets,
            "fichiers": [],
            "erreurs": [{"erreur": type(exc).__name__, "message": str(exc)}],
        }
    fichiers = []
    for item in classes:
        motifs = []
        if item["taille_octets"] >= seuil_octets:
            motifs.append("taille_superieure_ou_egale_au_seuil")
        if item["binaire"]:
            motifs.append("contenu_binaire_nul_dans_les_8192_premiers_octets")
        if motifs:
            fichiers.append({
                "fichier": item["fichier"],
                "taille_octets": item["taille_octets"],
                "binaire_probable": item["binaire"],
                "motifs": motifs,
            })
    fichiers.sort(key=lambda item: (-item["taille_octets"], item["fichier"]))
    return {
        "succes": not erreurs,
        "seuil_octets": seuil_octets,
        "source_mesure": "blobs de l'index Git (étape 0)",
        "fichiers": fichiers,
        "erreurs": erreurs,
        "limites": [
            "L'index local est mesuré, pas tout l'historique Git ni des fichiers non suivis.",
            "Le binaire est une heuristique NUL dans les 8192 premiers octets; certains formats ou pointeurs LFS ne sont pas reconnus.",
            "Un fichier gros ou binaire peut être une ressource légitime; aucun contenu ni index n'est modifié.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seuil-mib", type=int, default=10, help="Seuil inclusif en Mio (défaut : 10)")
    args = parser.parse_args(argv)
    resultat = verifier_fichiers_volumineux(seuil_octets=args.seuil_mib * 1024 * 1024)
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if resultat["succes"] else 1


if __name__ == "__main__":
    sys.exit(main())
