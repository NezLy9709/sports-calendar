"""Система «интересности» матчей КХЛ: сумма рейтингов двух команд (1–5)."""

LABELS = {
    "very": "🔥 Очень интересный матч",
    "notable": "👀 Стоит обратить внимание",
    "regular": "",
}


def validate(cfg):
    for team, value in cfg.get("ratings", {}).items():
        if not isinstance(value, int) or not 1 <= value <= 5:
            raise ValueError(f"Рейтинг «{team}» должен быть целым числом от 1 до 5, а не {value!r}")


def interest(home, away, cfg):
    """Возвращает (сумма, метка): метка — very / notable / regular."""
    ratings = cfg.get("ratings", {})
    default = cfg.get("default_rating", 2)
    total = ratings.get(home, default) + ratings.get(away, default)
    if total >= cfg.get("very_interesting_min", 9):
        return total, "very"
    if total >= cfg.get("notable_min", 6):
        return total, "notable"
    return total, "regular"
