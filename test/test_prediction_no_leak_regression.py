from core.catalog.features import EtatEquipes


def _match(day, home, away, hg, ag):
    result = "H" if hg > ag else "A" if hg < ag else "D"
    return {"date": day, "home": home, "away": away,
            "fthg": hg, "ftag": ag, "ftr": result}


def test_prediction_features_exclude_results_after_kickoff_and_without_time():
    state = EtatEquipes()
    matches = [
        _match("2025-01-01 12:00:00", "Home", "X1", 1, 0),
        _match("2025-01-02 12:00:00", "Home", "X2", 2, 0),
        _match("2025-01-01 13:00:00", "Home", "X4", 3, 0),
        _match("2025-01-02 13:00:00", "Home", "X5", 4, 0),
        _match("2025-01-02 14:00:00", "Home", "X6", 5, 0),
        _match("2025-01-01 12:00:00", "Away", "Y1", 0, 1),
        _match("2025-01-02 12:00:00", "Away", "Y2", 0, 2),
        _match("2025-01-01 13:00:00", "Away", "Y4", 0, 3),
        _match("2025-01-02 13:00:00", "Away", "Y5", 0, 4),
        _match("2025-01-02 14:00:00", "Away", "Y6", 0, 5),
        _match("2025-01-03 13:00:00", "Home", "X3", 7, 0),
        _match("2025-01-03 15:00:00", "Away", "Y3", 6, 0),
    ]
    for match in matches:
        state.mettre_a_jour(match)

    # Le résultat domicile de 13:00 peut être utilisé à 14:00, mais pas celui de 15:00.
    before_later_result = state.predire("Home", "Away", "2025-01-03 14:00:00")
    after_later_result = state.predire("Home", "Away", "2025-01-03 16:00:00")
    assert before_later_result is not None
    assert after_later_result is not None
    assert before_later_result["marques_h"] == 4.2
    assert before_later_result["marques_a"] == 0.0
    assert after_later_result["marques_h"] == 4.2
    assert after_later_result["marques_a"] == 1.2

    # Sans heure cible, aucun résultat du jour cible n'est admis.
    no_kickoff_time = state.predire("Home", "Away", "2025-01-03")
    assert no_kickoff_time is not None
    assert no_kickoff_time["marques_h"] == 3.0
    assert no_kickoff_time["marques_a"] == 0.0


def test_h2h_exclut_les_matchs_a_la_date_cible_et_apres(monkeypatch):
    from core.predictions import nouveau_prediction

    captured = {}

    def fetchall(query, params=None, **_kwargs):
        captured["query"] = query
        captured["params"] = params
        return []

    monkeypatch.setattr(nouveau_prediction, "db_fetchall", fetchall)
    assert nouveau_prediction._get_h2h("Home", "Away", "2025-01-03") is None
    assert "date < ?" in captured["query"]
    assert captured["params"][-1] == "2025-01-03"
    assert "fthg IS NOT NULL" in captured["query"]


def test_h2h_cutoff_horodate_exclut_date_only_du_jour_cible(monkeypatch):
    from core.predictions import nouveau_prediction

    captured = {}
    rows = [
        ("Home", "Away", 9, 0),  # YYYY-MM-DD du jour cible, heure inconnue
        ("Away", "Home", 0, 1),  # date antérieure conservée
    ]

    def fetchall(query, params=None, **_kwargs):
        captured["query"] = query
        captured["params"] = params
        cutoff = params[-1]
        # Représente le filtre SQL « date < ? » sur les dates stockées.
        return [row for row, day in zip(rows, ("2025-01-03", "2025-01-02"))
                if day < cutoff]

    monkeypatch.setattr(nouveau_prediction, "db_fetchall", fetchall)
    h2h = nouveau_prediction._get_h2h(
        "Home", "Away", "2025-01-03T14:30:00+01:00"
    )

    assert "date < ?" in captured["query"]
    assert captured["params"][-1] == "2025-01-03"
    assert h2h == {"victoires_h": 1, "nuls": 0, "victoires_a": 0, "total": 1}
