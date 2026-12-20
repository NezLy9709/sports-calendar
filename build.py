import html
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from sportcal import f1, ics, khl, nhl

SOURCES = {"nhl": ("НХЛ", nhl.collect), "f1": ("Формула 1", f1.collect)}

PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Спортивный календарь</title>
<style>
body{font-family:system-ui,sans-serif;max-width:40rem;margin:2rem auto;padding:0 1rem;line-height:1.5}
li{margin:1rem 0} code{word-break:break-all;background:#eee;padding:.1rem .3rem;border-radius:4px}
@media (prefers-color-scheme:dark){body{background:#161616;color:#eee}code{background:#333}a{color:#8ab4f8}}
</style></head><body>
<h1>Спортивный календарь</h1>
<p>Обновлено: __UPDATED__ UTC. Подписка обновляется автоматически.</p>
<ul>
__ROWS__
</ul>
<p><small>Google Calendar: «Другие календари» → «Добавить» → «По URL» → вставить ссылку выше.
Apple: нажать «Подписаться».</small></p>
<script>
document.querySelectorAll('a[data-ics]').forEach(function(a){
  var u = new URL(a.dataset.ics, location.href);
  a.href = 'webcal://' + u.host + u.pathname;
});
document.querySelectorAll('code[data-url]').forEach(function(c){
  c.textContent = new URL(c.dataset.url, location.href).href;
});
</script></body></html>
"""


def load_config(path="config.toml"):
    with open(path, "rb") as fh:
        cfg = tomllib.load(fh)
    khl.validate(cfg.get("khl", {}))
    return cfg


def render_index(files, now):
    rows = "\n".join(
        f'<li><b>{html.escape(title)}</b> — событий: {count}<br>'
        f'<a data-ics="{name}" href="{name}">Подписаться (iPhone/Mac)</a><br>'
        f'Ссылка для Google Calendar: <code data-url="{name}"></code></li>'
        for name, title, count in files
    )
    return PAGE.replace("__ROWS__", rows).replace("__UPDATED__", f"{now:%Y-%m-%d %H:%M}")


def run(cfg, now, out_dir, sources=None):
    sources = sources or SOURCES
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    alarm = int(cfg.get("alarm_minutes", 0))
    files, all_events, failed = [], [], []

    for key, (title, collect) in sources.items():
        if not cfg.get(key, {}).get("enabled", True):
            continue
        try:
            events = collect(cfg, now)
        except Exception as exc:  # источник недоступен — не публикуем неполный календарь
            print(f"[ОШИБКА] {title}: {exc}", file=sys.stderr)
            failed.append(key)
            continue
        text = ics.build_ics(events, f"Спорт: {title}", now, alarm)
        (out / f"{key}.ics").write_text(text, encoding="utf-8", newline="")
        files.append((f"{key}.ics", title, len(events)))
        all_events.extend(events)
        print(f"{title}: {len(events)} событий")

    if failed:
        return False

    text = ics.build_ics(all_events, "Спорт: всё", now, alarm)
    (out / "sports.ics").write_text(text, encoding="utf-8", newline="")
    files.insert(0, ("sports.ics", "Всё вместе", len(all_events)))
    (out / "index.html").write_text(render_index(files, now), encoding="utf-8")
    return True


if __name__ == "__main__":
    ok = run(load_config(), datetime.now(timezone.utc), "site")
    sys.exit(0 if ok else 1)
