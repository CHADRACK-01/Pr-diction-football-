from types import SimpleNamespace


def test_recompense_parrainage_echec_transitoire_puis_retry_sans_double_credit(monkeypatch):
    from core.privacy import operations as privacy_operations
    from telegram_bot.handlers import start

    handlers = []

    class FakeBot:
        def message_handler(self, **kwargs):
            return lambda handler: handlers.append(handler) or handler

        def callback_query_handler(self, **kwargs):
            return lambda handler: handler

    start.enregistrer_start_handlers(FakeBot())
    welcome = handlers[0]

    users_exist = {10: False, 20: True}
    associations = {}
    credits = {}
    credit_calls = []
    attempts = {"filleul": 0}
    referral_attempts = {"count": 0}

    monkeypatch.setattr(start, "est_banni", lambda _user_id: False)
    monkeypatch.setattr(privacy_operations, "consentement_valide", lambda _user_id: True)
    monkeypatch.setattr(start, "utilisateur_existe", lambda user_id: users_exist.get(user_id, False))

    def register(user_id, _username, _first_name):
        if users_exist.get(user_id, False):
            return False
        users_exist[user_id] = True
        return True

    monkeypatch.setattr(start, "enregistrer_utilisateur", register)
    monkeypatch.setattr(start, "get_user_info", lambda user_id: {"user_id": user_id} if user_id == 20 else None)

    def set_referral(user_id, referrer_id):
        referral_attempts["count"] += 1
        if referral_attempts["count"] == 1:
            return False  # échec transitoire avant toute écriture
        if user_id in associations:
            return False
        associations[user_id] = referrer_id
        return True

    monkeypatch.setattr(start, "set_parrain", set_referral)
    monkeypatch.setattr(start, "get_parrain", lambda user_id: associations.get(user_id))

    def credit(reference, beneficiary_id, _days, _source):
        credit_calls.append((reference, beneficiary_id))
        if beneficiary_id == 10:
            attempts["filleul"] += 1
            if attempts["filleul"] == 1:
                return "echec"
        if reference in credits:
            return "deja"
        credits[reference] = beneficiary_id
        return "ok"

    monkeypatch.setattr(start, "crediter_premium", credit)
    monkeypatch.setattr(start, "envoyer_menu_principal", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(start, "log_error", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(start, "log_info", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(start, "log_warning", lambda *_args, **_kwargs: None)

    def message(text):
        return SimpleNamespace(
            from_user=SimpleNamespace(id=10, username="filleul", first_name="Filleul"),
            chat=SimpleNamespace(id=10),
            text=text,
        )

    # Premier /start : lien persisté, mais crédit du filleul en échec transitoire.
    welcome(message("/start REF20"))
    assert associations == {10: 20}
    assert referral_attempts["count"] == 2
    assert len(credits) == 1  # le parrain a déjà reçu sa récompense

    # L'utilisateur existe déjà et ne renvoie pas son code : le crédit manquant reprend.
    welcome(message("/start"))
    assert len(credits) == 2
    assert set(beneficiary for _, beneficiary in credit_calls) == {10, 20}

    # Répétitions supplémentaires : références stables, aucun nouveau crédit.
    welcome(message("/start"))
    assert len(credits) == 2
    assert len(credit_calls) == 6
    assert sum(1 for _, beneficiary in credit_calls if beneficiary == 10) == 3
    assert sum(1 for _, beneficiary in credit_calls if beneficiary == 20) == 3
    assert set(credits.values()) == {10, 20}
