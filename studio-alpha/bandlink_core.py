"""Local BandLink data and share helpers. No HTTP calls or credentials."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

CABINET = "https://band.link/manage/bandlinks"
CHANNELS = ("Telegram", "VK", "YouTube Shorts", "Instagram Reels")
METRICS = ("Просмотры", "Клики", "Пресейвы")
ADMIN = {"manage", "admin", "analytics", "auth", "oauth", "oauth2", "dashboard",
         "login", "signin", "signup", "account", "register", "settings", "info",
         "modules", "help", "api", "logout", "redirect", "terms", "support", "blog"}
HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)?(?:band\.link|bnd\.lc|muz\.lc)")


def public_url(value):
    """Canonical public HTTPS link. Never share a cabinet, sign-in URL or private query."""
    raw = value.strip()
    if not raw:
        return ""
    if len(raw) > 800 or "\\" in raw or any(c.isspace() or unicodedata.category(c)[0] == "C" for c in raw):
        raise ValueError("Вставь одну короткую ссылку целиком, без пробелов.")
    if raw.startswith("//"):
        raise ValueError("Укажи адрес с https:// или начни с домена.")
    if "://" not in raw:
        raw = "https://" + raw
    try:
        url = urlsplit(raw)
    except ValueError:
        raise ValueError("Не удалось разобрать адрес.")
    host = url.netloc.lower()
    if url.scheme not in ("https", "http") or not url.netloc.isascii() or not HOST.fullmatch(host):
        raise ValueError("Поддерживаются band.link, bnd.lc и muz.lc, включая поддомены.")
    try:
        path = unquote(url.path, errors="strict")
        args = parse_qsl(url.query, keep_blank_values=True, max_num_fields=12, errors="strict")
    except (UnicodeError, ValueError):
        raise ValueError("Некорректная кодировка ссылки.")
    parts = path.strip("/").split("/")
    if (not path.strip("/") or any(p in (".","..","") or p.casefold() in ADMIN for p in parts)
            or host.split(".")[0] in ADMIN or "//" in path):
        raise ValueError("Нужна публичная ссылка для слушателей. Скопируй её кнопкой «Поделиться» в BandLink.")
    if not re.fullmatch(r"[\w.~@+/-]+", path) or url.fragment:
        raise ValueError("Скопируй прямую ссылку на страницу из BandLink без фрагмента и служебных символов.")
    if any(not re.fullmatch(r"utm_[a-z0-9_]+", key.lower()) or any(ord(c)<32 for c in v)
           for key,v in args):
        raise ValueError("Возьми ссылку из «Поделиться» или «Кампании». Поддерживаются только параметры utm_.")
    normalized = "https://" + host + quote(path, safe="/@+") + (("?" + urlencode(args)) if args else "")
    if len(normalized) > 800:
        raise ValueError("Ссылка слишком длинная для публикации. Возьми короткий адрес в BandLink.")
    return normalized


def barcode(value):
    code = value.strip().replace(" ", "").replace("-", "")
    if not code:
        return ""
    if not re.fullmatch(r"[0-9]{12,13}", code):
        raise ValueError("UPC должен содержать 12 цифр, EAN — 13. Можно оставить поле пустым.")
    if sum(int(n) * (1 if i%2 == 0 else 3) for i,n in enumerate(reversed(code))) % 10:
        raise ValueError("Контрольная цифра UPC/EAN не совпадает. Проверь код у дистрибьютора.")
    return code


def qr_png(value, scale=12):
    import segno
    url = public_url(value)
    if not url:
        raise ValueError("Сначала укажи ссылку.")
    buf = io.BytesIO()
    segno.make_qr(url, error="m").save(buf, kind="png", scale=scale, border=4, dark="black", light="white")
    return buf.getvalue()


def release_post(artist, title, when, presave, url):
    url = public_url(url)
    if not url:
        raise ValueError("Сначала привяжи страницу релиза.")
    title = " ".join(title.split())
    date = ""
    if presave and when:
        import datetime
        try:
            date = "  ·  " + datetime.date.fromisoformat(when).strftime("%d.%m.%Y")
        except ValueError:
            pass
    action = "Сохрани до премьеры" if presave else "Слушай на любимой площадке"
    return f"{artist} — «{title}»{date}\n\n{action}\n{url}"


def signature(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def guess_columns(fields):
    groups = ({"просмотры","просмотров","визиты","просмотрыстраницы","views","pageviews","visits"},
              {"клики","кликов","переходы","clicks","linkclicks","переходынаплощадки"},
              {"пресейвы","пресэйвы","пресейвов","presaves","presave"})
    keys = [re.sub(r"[\W_]+", "", field.casefold()) for field in fields]
    return tuple(next((i for i,key in enumerate(keys) if key in aliases), -1) for aliases in groups)


def csv_rows(data):
    if not data or len(data)>6*1024*1024:
        raise ValueError("Выбери непустой CSV размером до 6 МБ.")
    try:
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            raw = data.decode("utf-16")
        else:
            try:
                raw = data.decode("utf-8-sig")
            except UnicodeError:
                raw = data.decode("cp1251")
    except UnicodeError:
        raise ValueError("Сохрани таблицу в UTF-8.")
    if "\x00" in raw:
        raise ValueError("Ожидается текстовый файл CSV или TSV.")
    sample = [r for r in raw.splitlines() if r.strip()][:40]
    if not sample:
        raise ValueError("Пустая таблица.")
    if sample[0].lower() in ("sep=;", "sep=,", "sep=\t"):
        delim = sample[0][-1]
        raw = raw.partition("\n")[2]
    else:
        def score(char):
            examples = list(csv.reader(sample, delimiter=char))
            return (sum(len(r)>1 for r in examples), max((len(r) for r in examples), default=0))
        delim = max((";", "\t", ","), key=score)
    rows = []
    try:
        for r in csv.reader(io.StringIO(raw, newline=""), delimiter=delim, strict=True):
            if not any(v.strip() for v in r):
                continue
            if len(rows)>=30000 or len(r)>100 or any(len(v)>8192 for v in r):
                raise ValueError("Выбери отдельную таблицу статистики до 30 000 строк и 100 столбцов.")
            rows.append(tuple(v.strip() for v in r))
    except csv.Error:
        raise ValueError("Не удалось прочитать CSV. Проверь разделитель и кавычки.")
    if len(rows)<2:
        raise ValueError("В таблице нужны заголовки и хотя бы одна строка данных.")
    return rows


def summary(rows, columns, first, last):
    """Inclusive zero-based data range. No silent coercion or partial imports."""
    active = [c for c in columns if c!=-1]
    if len(columns)!=3 or not active or min(active)<0 or len(active)!=len(set(active)):
        raise ValueError("Выбери разные столбцы для нужных показателей.")
    if not 0<=first<=last<len(rows):
        raise ValueError("Проверь границы диапазона.")
    result = []
    for c in columns:
        if c == -1:
            result.append(None)
            continue
        total = 0
        for i in range(first,last+1):
            row = rows[i]
            if first!=last and any(cell.casefold().strip(" :") in {"итого","всего","total","summary"} for cell in row):
                raise ValueError("Выбери либо строку итога, либо строки без итога.")
            v = row[c] if c<len(row) else ""
            if not re.fullmatch(r"(?:[0-9]{1,15}|[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3}){1,4})(?:[.,]0+)?", v):
                raise ValueError(f"Строка {i+1}, столбец {c+1}. Нужно целое неотрицательное число.")
            total += int(re.sub(r"\s", "", re.split(r"[.,]", v)[0]))
            if total>10**15:
                raise ValueError("Сумма выходит за пределы счётчика.")
        result.append(total)
    return tuple(result)


class BandLinks:
    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE IF NOT EXISTS band_release(
                tid INTEGER PRIMARY KEY REFERENCES track(id) ON DELETE CASCADE,
                url TEXT NOT NULL, upc TEXT NOT NULL, presave INTEGER NOT NULL, aliases TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS band_snapshot(
                id INTEGER PRIMARY KEY, tid INTEGER NOT NULL REFERENCES track(id) ON DELETE CASCADE,
                label TEXT NOT NULL, views INTEGER, clicks INTEGER, saves INTEGER,
                fingerprint TEXT NOT NULL, UNIQUE(tid,fingerprint));
        """)

    def get(self, tid):
        r = self.db.execute("SELECT url,upc,presave,aliases FROM band_release WHERE tid=?", (tid,)).fetchone()
        if not r:
            return dict(url="", upc="", presave=False, aliases={})
        return dict(url=r[0], upc=r[1], presave=bool(r[2]), aliases=json.loads(r[3]))

    def save(self, tid, url, upc="", presave=False, aliases=None):
        if not tid:
            raise ValueError("Выбери проект.")
        main = public_url(url)
        code = barcode(upc)
        links = {}
        for channel, value in (aliases or {}).items():
            if channel not in CHANNELS:
                raise ValueError("Неизвестный канал.")
            link = public_url(value)
            if link:
                links[channel] = link
        if not main and links:
            raise ValueError("Для кампаний нужна основная ссылка.")
        with self.db:
            self.db.execute("""INSERT INTO band_release(tid,url,upc,presave,aliases)
                VALUES(?,?,?,?,?) ON CONFLICT(tid) DO UPDATE SET url=excluded.url,
                upc=excluded.upc,presave=excluded.presave,aliases=excluded.aliases""",
                (tid, main, code, int(bool(presave)), json.dumps(links, sort_keys=True)))

    def url(self, tid, channel=""):
        data = self.get(tid)
        return public_url(data["aliases"].get(channel) or data["url"])

    def add_report(self, tid, label, data, rows, columns, first, last):
        if not tid or not label.strip() or len(label)>100:
            raise ValueError("Введи период или название отчёта.")
        counts = summary(rows, columns, first, last)
        stamp = signature(f"{hashlib.sha256(data).hexdigest()}|{first}|{last}|{tuple(columns)}")
        with self.db:
            insert = self.db.execute("""INSERT INTO band_snapshot(tid,label,views,clicks,saves,fingerprint)
                VALUES(?,?,?,?,?,?) ON CONFLICT(tid,fingerprint) DO NOTHING""",
                (tid,label.strip(),*counts,stamp))
            if not insert.rowcount:
                raise ValueError("Этот диапазон с теми же столбцами уже импортирован для трека.")

    def reports(self, tid):
        return self.db.execute("SELECT id,label,views,clicks,saves FROM band_snapshot WHERE tid=? ORDER BY id DESC",
                               (tid,)).fetchall()

    def remove_report(self, tid, key):
        with self.db:
            self.db.execute("DELETE FROM band_snapshot WHERE tid=? AND id=?", (tid,key))

    def archive(self, tid):
        data = self.get(tid)
        data["reports"] = [dict(zip(("label","views","clicks","presaves"),tuple(r)[1:])) for r in self.reports(tid)]
        return data
