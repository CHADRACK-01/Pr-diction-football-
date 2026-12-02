"""Tests du planificateur de tâches (core/scheduling/scheduler.py).

Deux comportements sont couverts :
- après un redémarrage, les tâches quotidiennes manquées sont rattrapées ;
- une tâche qui échoue n'est pas enregistrée comme exécutée, afin qu'elle
  soit retentée au cycle suivant.
"""

import sys
import types
from datetime import datetime

import core.scheduling.jobs as jobs_module
import core.scheduling.scheduler as scheduler_module
from core.scheduling.scheduler import lancer_scheduler


class _ArretBoucle(BaseException):
    """Sortie de la boucle infinie ; hors de ``Exception`` pour ne pas être capturée."""


def _arreter_la_boucle(_secondes):
    raise _ArretBoucle()


def _installer_modules_administration(monkeypatch):
    """Remplace les modules d'administration importés par le scheduler."""
    alertes_live = types.ModuleType("core.administration.alertes_live")
    alertes_live.verifier_buts_live = lambda bot: 0
    monkeypatch.setitem(sys.modules, "core.administration.alertes_live", alertes_live)

    alerte_apis = types.ModuleType("core.administration.alerte_apis")
    alerte_apis.verifier_et_alerter = lambda alerter: None
    monkeypatch.setitem(sys.modules, "core.administration.alerte_apis", alerte_apis)


def _executer_un_cycle(monkeypatch, *, heure, minute=0, jobs=None, deja_execute=None):
    """Exécute un unique cycle du scheduler avec une horloge simulée."""
    _installer_modules_administration(monkeypatch)
    monkeypatch.setattr(scheduler_module, "log_info", lambda *args, **kwargs: None)
    monkeypatch.setattr(scheduler_module, "log_error", lambda *args, **kwargs: None)

    fonctions = {
        "mettre_a_jour_resultats": lambda: 0,
        "telecharger_matchs": lambda: 0,
        "nettoyer_matchs_anciens": lambda: 0,
    }
    fonctions.update(jobs or {})
    for nom, fonction in fonctions.items():
        monkeypatch.setattr(jobs_module, nom, fonction)

    instant = datetime(2024, 3, 4, heure, minute)

    class _Horloge:
        @classmethod
        def now(cls, tz=None):
            return instant

    monkeypatch.setattr(scheduler_module, "datetime", _Horloge)
    monkeypatch.setattr(scheduler_module.time, "sleep", _arreter_la_boucle)

    executions = dict(deja_execute or {})

    def obtenir_derniere_execution(cle, defaut=None):
        return executions.get(cle, defaut)

    def persister_derniere_execution(cle, date_str):
        executions[cle] = date_str

    try:
        lancer_scheduler(
            bot=None,
            timezone=None,
            initialiser_bdd=lambda: None,
            get_parametre=lambda cle, defaut=None: defaut,
            obtenir_derniere_execution=obtenir_derniere_execution,
            persister_derniere_execution=persister_derniere_execution,
            expirer_premiums=lambda: 0,
            sleep_seconds=0,
        )
    except _ArretBoucle:
        pass

    return executions


def test_rattrapage_des_taches_manquees_apres_redemarrage(monkeypatch):
    """À 4 h, les tâches de 2 h et 3 h non exécutées sont rattrapées."""
    lancees = []

    def job_resultats():
        lancees.append("maj_resultats")
        return 3

    def job_telechargement():
        lancees.append("telechargement")
        return 5

    executions = _executer_un_cycle(
        monkeypatch,
        heure=4,
        jobs={
            "mettre_a_jour_resultats": job_resultats,
            "telecharger_matchs": job_telechargement,
        },
    )

    assert "maj_resultats" in lancees
    assert "telechargement" in lancees
    assert executions["maj_resultats"] == "2024-03-04"
    assert executions["telechargement"] == "2024-03-04"


def test_tache_deja_faite_non_relancee(monkeypatch):
    """Une tâche déjà exécutée aujourd'hui n'est pas relancée."""
    lancees = []

    def job_resultats():
        lancees.append("maj_resultats")
        return 3

    _executer_un_cycle(
        monkeypatch,
        heure=4,
        jobs={"mettre_a_jour_resultats": job_resultats},
        deja_execute={"maj_resultats": "2024-03-04"},
    )

    assert "maj_resultats" not in lancees


def test_echec_non_enregistre_comme_fait(monkeypatch):
    """Un job qui lève une exception ne doit pas être marqué comme fait."""
    def job_en_echec():
        raise RuntimeError("échec simulé")

    executions = _executer_un_cycle(
        monkeypatch,
        heure=4,
        jobs={
            "mettre_a_jour_resultats": job_en_echec,
            "telecharger_matchs": job_en_echec,
        },
    )

    assert "maj_resultats" not in executions
    assert "telechargement" not in executions
