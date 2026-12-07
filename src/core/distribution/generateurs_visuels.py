"""Rendu local d'images verticales pour la fonctionnalité Instagram Story."""

from __future__ import annotations

import base64
import io
import math
import textwrap
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from core.configuration import lire_env
from core.utils.logs import log_error

TAILLE_STORY = (1080, 1920)
TAILLE_MAX_LOGO = 2 * 1024 * 1024


def _texte_ticket(valeur: Any, maximum: int, champ: str) -> str:
    if not isinstance(valeur, str):
        raise ValueError(f"Le champ {champ} doit être du texte.")
    valeur = " ".join(valeur.split())
    if not valeur or len(valeur) > maximum:
        raise ValueError(f"Le champ {champ} est vide ou trop long.")
    return valeur


def _police(ImageFont: Any, taille: int, gras: bool = False) -> Any:
    chemins = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if gras
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"
        if gras
        else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    )
    for chemin in chemins:
        if Path(chemin).is_file():
            try:
                return ImageFont.truetype(chemin, size=taille)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=taille)
    except TypeError:
        return ImageFont.load_default()


def generer_template_story_instagram(
    ticket: Mapping[str, Any], logo_bytes: bytes | None = None
) -> dict[str, Any]:
    """Produit une story PNG 1080×1920 en base64 à partir d'un ticket fourni.

    Aucun match, prono ou logo n'est inventé. Si ``logo_bytes`` est absent,
    le chemin local ``INSTAGRAM_STORY_LOGO_PATH`` doit être configuré.
    Cette fonction ne publie rien sur Instagram.
    """
    try:
        if not isinstance(ticket, Mapping):
            raise ValueError("Le ticket doit être un objet.")
        match = _texte_ticket(ticket.get("match"), 120, "match")
        pronostic = _texte_ticket(ticket.get("pronostic", ticket.get("prono")), 180, "pronostic")
        cote = ticket.get("cote")
        if cote is not None:
            if isinstance(cote, bool) or not isinstance(cote, int | float):
                raise ValueError("La cote doit être un nombre décimal valide.")
            if not math.isfinite(float(cote)) or float(cote) <= 1:
                raise ValueError("La cote doit être finie et supérieure à 1.")

        if logo_bytes is None:
            chemin_logo = lire_env("INSTAGRAM_STORY_LOGO_PATH")
            if not chemin_logo:
                log_error("Logo requis pour générer la story Instagram", "DISTRIBUTION")
                return {
                    "succes": False,
                    "statut": "logo_manquant",
                    "message_retour": "Configurer INSTAGRAM_STORY_LOGO_PATH ou fournir un logo valide.",
                }
            try:
                logo_bytes = Path(chemin_logo).expanduser().read_bytes()
            except OSError as exc:
                log_error("Logo Instagram inaccessible", "DISTRIBUTION", exception=exc)
                return {
                    "succes": False,
                    "statut": "logo_indisponible",
                    "message_retour": "Le logo configuré est indisponible.",
                }
        if not isinstance(logo_bytes, bytes) or not logo_bytes or len(logo_bytes) > TAILLE_MAX_LOGO:
            raise ValueError("Le logo est invalide ou dépasse la taille autorisée.")

        from PIL import Image, ImageDraw, ImageFont, ImageOps

        with Image.open(io.BytesIO(logo_bytes)) as source_logo:
            if source_logo.width * source_logo.height > 16_000_000:
                raise ValueError("Les dimensions du logo dépassent la limite autorisée.")
            source_logo.load()
            logo = ImageOps.contain(source_logo.convert("RGBA"), (260, 180))

        image = Image.new("RGB", TAILLE_STORY, "#101a2d")
        dessin = ImageDraw.Draw(image)
        largeur, hauteur = TAILLE_STORY
        dessin.rounded_rectangle((48, 48, largeur - 48, hauteur - 48), radius=54, outline="#243b61", width=5)
        dessin.rounded_rectangle((82, 82, largeur - 82, 245), radius=38, fill="#172743")
        image.paste(logo, ((largeur - logo.width) // 2, 115), logo)

        titre_font = _police(ImageFont, 72, gras=True)
        texte_font = _police(ImageFont, 58, gras=True)
        details_font = _police(ImageFont, 42)
        petit_font = _police(ImageFont, 34)
        dessin.text((110, 330), "TICKET DU JOUR", font=titre_font, fill="#ffffff")
        dessin.rounded_rectangle((100, 465, largeur - 100, 1365), radius=50, fill="#172743", outline="#f2a541", width=5)

        y = 555
        for libelle, valeur in (("MATCH", match), ("PRONOSTIC", pronostic)):
            dessin.text((150, y), libelle, font=petit_font, fill="#f2a541")
            y += 68
            lignes = textwrap.wrap(valeur, width=28) or [valeur]
            for ligne in lignes[:3]:
                dessin.text((150, y), ligne, font=texte_font, fill="#ffffff")
                y += 78
            y += 72
        if cote is not None:
            dessin.text((150, min(y, 1265)), f"Cote fournie : {float(cote):.2f}", font=details_font, fill="#cbd5e1")

        dessin.text((120, 1480), "Pronostic indicatif : aucun résultat n'est garanti.", font=details_font, fill="#dbeafe")
        dessin.text((120, 1560), "Jouez de manière responsable.", font=details_font, fill="#dbeafe")
        dessin.text((120, 1690), "#Kinshasa  #Football", font=petit_font, fill="#f2a541")

        sortie = io.BytesIO()
        image.save(sortie, format="PNG", optimize=True)
        contenu = sortie.getvalue()
        return {
            "succes": True,
            "statut": "image_generee",
            "mime_type": "image/png",
            "dimensions": {"largeur": largeur, "hauteur": hauteur},
            "image_base64": base64.b64encode(contenu).decode("ascii"),
            "message_retour": "Image de story générée localement; aucune publication n'a été effectuée.",
        }
    except (ImportError, OSError, TypeError, ValueError) as exc:
        log_error("Génération de story Instagram impossible", "DISTRIBUTION", exception=exc)
        return {
            "succes": False,
            "statut": "generation_impossible",
            "message_retour": "La story Instagram n'a pas pu être générée; l’administration a été alertée.",
        }
    except Exception as exc:
        log_error("Erreur inattendue de génération de story Instagram", "DISTRIBUTION", exception=exc)
        return {
            "succes": False,
            "statut": "erreur",
            "message_retour": "La story Instagram n'a pas pu être générée; l’administration a été alertée.",
        }
