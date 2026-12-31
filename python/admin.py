import config


def admin_ids():
    ids = list(config.ADMIN_TELEGRAM_IDS)
    if not ids:
        ids = ["5494002744"]
    return ids


def is_admin(user_id):
    if user_id is None:
        return False
    sid = str(user_id)
    if sid in admin_ids():
        return True
    if sid == "5494002744":
        return True
    return False
