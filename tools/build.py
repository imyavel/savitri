# -*- coding: utf-8 -*-
"""Сборка раздела «Савитри» (https://imyavel.github.io/savitri/) из data/cantos.json и md-файлов переводов.

    python -X utf8 tools/build.py [--import КАТАЛОГ]

Без аргументов: читает data/cantos.json и text/*.md, пишет index.html, book-NN/canto-NN/index.html, sitemap.xml.
--import КАТАЛОГ: сначала копирует из каталога в text/ md-файлы, названные в cantos.json, и PDF
(поле pdf.source) под постоянным именем pdf.file.

Формат md-файла песни (тот же, что у сборщика PDF): первые две непустые строки — заголовок («ПЕСНЬ ПЕРВАЯ» и
название), последняя непустая — концовка, если начинается с «КОНЕЦ» (у части песней в издании её нет: тогда это
последний стих), остальные — стихи; пустая строка — разрыв между частями песни, два
пробела в начале строки — абзацный отступ. Оба варианта песни обязаны совпадать по числу стихов и по местам
разрывов: строка N одного варианта стоит на странице напротив строки N другого.

Только стандартная библиотека Python 3.
"""
import hashlib
import html
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://imyavel.github.io/savitri/"
HUB = "https://imyavel.github.io/"
FONTS = ("https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500"
         "&family=EB+Garamond:ital,wght@0,400;0,500;1,400&display=swap")
ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV"]
VARIANTS = (("white", "w", "Белый стих"), ("rhymed", "r", "Умеренно рифмованный"))
STATUS_DONE = "translated"
WIP = "в разработке"
LICENSE = ('Текст перевода доступен на условиях <a href="https://creativecommons.org/licenses/by/4.0/deed.ru" '
           'rel="license">Creative Commons Attribution 4.0 (CC BY 4.0)</a> — свободное копирование, '
           'распространение и адаптация при указании авторов и ссылки на этот сайт.')


def e(s):
    return html.escape(s, quote=True)


def fail(msg):
    sys.exit("build.py: " + msg)


# ---------------------------------------------------------------- данные

def load():
    data = json.loads((ROOT / "data" / "cantos.json").read_text(encoding="utf-8"))
    if len(data["cantos"]) != 49:
        fail("в cantos.json должно быть 49 песней, найдено %d" % len(data["cantos"]))
    return data


def parse_md(path):
    """-> {'head': 'ПЕСНЬ ПЕРВАЯ', 'title': 'ЗАРЯ-СИМВОЛ', 'end': '...', 'stanzas': [[(текст, отступ), ...], ...]}"""
    lines = path.read_text(encoding="utf-8-sig").split("\n")
    lines = [l.rstrip("\r") for l in lines]
    idx = [i for i, l in enumerate(lines) if l.strip()]
    if len(idx) < 4:
        fail("%s: слишком мало строк" % path.name)
    h1, h2, last = idx[0], idx[1], idx[-1]
    # название может занимать несколько строк подряд (до пустой строки)
    title_lines = []
    while h2 < len(lines) and lines[h2].strip():
        title_lines.append(lines[h2].strip())
        h2 += 1
    h2 -= 1
    end = lines[last].strip() if lines[last].startswith("КОНЕЦ") else ""
    stanzas, cur = [], []
    for i in range(h2 + 1, last if end else last + 1):
        raw = lines[i]
        if not raw.strip():
            if cur:
                stanzas.append(cur)
                cur = []
            continue
        cur.append((raw.strip(), raw.startswith("  ")))
    if cur:
        stanzas.append(cur)
    return {"head": lines[h1].strip(), "title": " ".join(title_lines), "end": end, "stanzas": stanzas}


def canto_dir(c):
    return "book-%02d/canto-%02d/" % (c["book"], c["canto"])


def ru_titles(c):
    """-> (название белого варианта, название рифмованного); у непереведённых оба равны."""
    ru = c.get("ru")
    if isinstance(ru, dict):
        return ru["white"], ru["rhymed"]
    return ru, ru


def title_html(c):
    w, r = ru_titles(c)
    if w is None:
        return '<span class="untitled" aria-label="без названия">*&nbsp;*&nbsp;*</span>'
    if w == r:
        return e(w)
    return "%s <span class=\"alt\">/ %s</span>" % (e(w), e(r))


def title_plain(c):
    w, r = ru_titles(c)
    if w is None:
        return "* * *"
    return w if w == r else "%s / %s" % (w, r)


def canto_label(c):
    return "Эпилог" if c["book"] == 12 else "Песнь " + ROMAN[c["canto"]]


def import_sources(data, src):
    src = Path(src)
    (ROOT / "text").mkdir(exist_ok=True)
    for c in data["cantos"]:
        for name in (c.get("files") or {}).values():
            if not (src / name).is_file():
                fail("нет файла %s" % (src / name))
            shutil.copyfile(src / name, ROOT / "text" / name)
            print("import", name)
    pdf = data.get("pdf") or {}
    if pdf.get("source"):
        if not (src / pdf["source"]).is_file():
            fail("нет файла %s" % (src / pdf["source"]))
        dst = ROOT / pdf["file"]
        dst.parent.mkdir(exist_ok=True)
        shutil.copyfile(src / pdf["source"], dst)
        print("import", pdf["source"], "->", pdf["file"])


# ---------------------------------------------------------------- общие части страниц

THEME_BOOT = ("<script>(function(){try{var d=document.documentElement,t=localStorage.getItem('savitri-theme'),"
              "m=localStorage.getItem('savitri-mode');if(t)d.dataset.theme=t;if(m)d.dataset.mode=m}catch(e){}})()"
              "</script>")


def asset(rel, name):
    """Адрес файла оформления с меткой его содержимого: после правки браузер не возьмёт старый из кеша."""
    data = (ROOT / "assets" / name).read_bytes().replace(b"\r\n", b"\n")
    return "%sassets/%s?v=%s" % (rel, name, hashlib.sha1(data).hexdigest()[:8])


def head(title, desc, url, rel, og_type="website"):
    return """<!DOCTYPE html>
<html lang="ru" data-mode="auto">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{u}">
<link rel="icon" type="image/svg+xml" href="{rel}assets/favicon.svg">
<meta name="theme-color" content="#faf6ec" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#13121b" media="(prefers-color-scheme: dark)">
<meta property="og:type" content="{ot}">
<meta property="og:site_name" content="Будущий Мир">
<meta property="og:locale" content="ru_RU">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{u}">
<meta property="og:image" content="{site}assets/og-cover.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{t}">
<meta name="twitter:description" content="{d}">
<meta name="twitter:image" content="{site}assets/og-cover.png">
{boot}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{fonts}">
<link rel="stylesheet" href="{css}">
</head>
""".format(t=e(title), d=e(desc), u=e(url), rel=rel, ot=og_type, site=SITE, boot=THEME_BOOT, fonts=e(FONTS),
           css=asset(rel, "site.css"))


THEME_BTN = ('<button class="theme" type="button" data-theme-toggle aria-label="Сменить тему: светлая или тёмная" '
             'title="Светлая / тёмная тема"><span aria-hidden="true"></span></button>')


def site_footer():
    return ('<footer class="foot wrap">\n  <p>Раздел сайта <a href="%s">«Будущий Мир»</a></p>\n'
            '  <p class="license">%s</p>\n</footer>\n' % (HUB, LICENSE))


def foot(rel):
    return '<script src="%s"></script>\n</body>\n</html>\n' % asset(rel, "site.js")


# ---------------------------------------------------------------- главная

def render_index(data, cantos, first_line):
    work, pdf = data["work"], data.get("pdf") or {}
    done = [c for c in cantos if c["status"] == STATUS_DONE]
    title = "%s. «%s. %s» — русский перевод" % (work["author"], work["title"], work["subtitle"])
    desc = ("Русский перевод поэмы Шри Ауробиндо «Савитри» по тексту первого издания 1950–1951 годов: "
            "построчно, в двух вариантах — белым стихом и умеренно рифмованный.")
    o = [head(title, desc, SITE, "")]
    o.append('<body class="home">\n<header class="bar">\n  <a class="back" href="%s">'
             '<span aria-hidden="true">←</span> Будущий Мир</a>\n  %s\n</header>\n<main class="wrap">\n'
             % (HUB, THEME_BTN))
    o.append('<section class="hero">\n  <p class="kicker">%s</p>\n  <h1>%s</h1>\n  <p class="sub">%s</p>\n'
             '  <div class="dawn" aria-hidden="true"></div>\n'
             % (e(work["author"]), e(work["title"]), e(work["subtitle"])))
    if first_line and done:
        o.append('  <p class="epigraph"><a href="%s#v1">%s</a></p>\n' % (canto_dir(done[0]), e(first_line)))
    model = ' · переводит модель %s' % e(work["translator"]) if work.get("translator") else ''
    o.append('  <p class="state">Русский перевод по тексту первого издания%s · переведено %d из %d песней</p>\n'
             '</section>\n\n' % (model, len(done), len(cantos)))

    o.append("""<section class="about">
  <p>«Савитри» — поэма Шри Ауробиндо: три части, двенадцать книг, сорок девять песней (считая эпилог), около
  двадцати четырёх тысяч стихов. Перевод сделан по тексту первого издания: часть первая вышла в 1950 году, части
  вторая и третья — в 1951-м (Sri Aurobindo Ashram, Пондишери). Английский текст распознан по скану издания и
  вычитан; оба перевода сверены с оригиналом построчно.</p>
  <p>Каждая песнь переводится дважды, и оба перевода построчные: строка перевода отвечает строке оригинала с тем же
  номером. Поэтому варианты можно читать рядом, стих против стиха.</p>
  <dl class="variants">
    <div><dt>Белый стих</dt><dd>Без рифмы и без строгого размера: мерило — точность смысла строки.</dd></div>
    <div><dt>Умеренно рифмованный</dt><dd>Ямбом, с нерегулярной рифмой: она есть не в каждой строке.</dd></div>
  </dl>
""")
    if pdf.get("file"):
        o.append('  <p class="pdf"><a href="%s">Скачать PDF</a> <span>— %s</span></p>\n'
                 % (e(pdf["file"]), e(pdf.get("covers", ""))))
    o.append("</section>\n\n")

    o.append('<nav class="toc" aria-labelledby="toc-h">\n  <h2 id="toc-h">Оглавление</h2>\n'
             '  <p class="toc-note">Английские названия — по оглавлению первого издания. Русские названия ещё не '
             'переведённых песней и названия книг предварительные.</p>\n')
    books = {b["book"]: b for b in data["books"]}
    for part in data["parts"]:
        o.append('  <section class="part" id="part-%d">\n    <h3><span>%s</span> <small>%s · %s</small></h3>\n'
                 % (part["part"], e(part["ru"]), e(part["books"]), e(part["year"])))
        for b in [b for b in data["books"] if b["part"] == part["part"]]:
            o.append('    <section class="book" id="book-%d">\n      <h4><span class="bn">%s</span> '
                     '<span class="bt">%s</span> <span class="en" lang="en">%s</span></h4>\n      <ol>\n'
                     % (b["book"], e(b["ru_num"]), e(b["ru"]), e(b["en"])))
            for c in [c for c in cantos if c["book"] == b["book"]]:
                num = "" if b["book"] == 12 else ROMAN[c["canto"]]
                en = ('<span class="en" lang="en">%s</span>' % e(c["en"])) if c.get("en") else \
                     '<span class="en">в первом издании без названия</span>'
                if c["status"] == STATUS_DONE:
                    o.append('        <li class="done"><span class="num">%s</span><a href="%s"><span class="ru">%s'
                             '</span>%s</a><span class="st">читать&nbsp;→</span></li>\n'
                             % (num, canto_dir(c), title_html(c), en))
                else:
                    o.append('        <li class="wip"><span class="num">%s</span><span class="ttl"><span class="ru">'
                             '%s</span>%s</span><span class="st">%s</span></li>\n' % (num, title_html(c), en, WIP))
            o.append("      </ol>\n    </section>\n")
        o.append("  </section>\n")
    o.append("</nav>\n</main>\n\n")
    o.append(site_footer())
    o.append(foot(""))
    return "".join(o)


# ---------------------------------------------------------------- страница песни

def nav_link(c, rel, direction):
    if c is None:
        return '<span class="nv %s empty"></span>' % direction
    arrow = "←" if direction == "prev" else "→"
    cap = "Предыдущая" if direction == "prev" else "Следующая"
    body = ('<small>%s</small><b>%s · %s</b>' % (cap, e(canto_label(c)), title_html(c)))
    if c["status"] == STATUS_DONE:
        return ('<a class="nv %s" href="%s%s" rel="%s"><span class="ar" aria-hidden="true">%s</span>'
                '<span class="tx">%s</span></a>' % (direction, rel, canto_dir(c), direction, arrow, body))
    return ('<span class="nv %s off"><span class="ar" aria-hidden="true">%s</span><span class="tx">%s'
            '<i>%s</i></span></span>' % (direction, arrow, body, WIP))


def render_canto(data, cantos, i, texts):
    c = cantos[i]
    rel = "../../"
    book = next(b for b in data["books"] if b["book"] == c["book"])
    part = next(p for p in data["parts"] if p["part"] == c["part"])
    tw, tr = texts["white"], texts["rhymed"]
    n_verses = sum(len(s) for s in tw["stanzas"])
    name_w, name_r = ru_titles(c)
    head_w = tw["head"].capitalize()
    plain = title_plain(c)
    head_t = head_w.rstrip("*¹²")   # знак сноски издания — только в заголовке страницы, не в title и описании
    title = "%s. %s — Савитри, %s | Шри Ауробиндо" % (head_t, plain, book["ru_num"].lower())
    desc = ("Шри Ауробиндо, «Савитри». %s, %s «%s»: построчный русский перевод по тексту первого издания в двух "
            "вариантах — белым стихом и умеренно рифмованный." % (book["ru_num"], head_t.lower(), plain))
    url = SITE + canto_dir(c)
    o = [head(title, desc, url, rel, "article")]
    o.append('<body class="canto">\n<header class="bar">\n'
             '  <a class="back" href="%s#book-%d" aria-label="К оглавлению"><span aria-hidden="true">←</span> '
             '<span class="lbl">Оглавление</span></a>\n'
             '  <div class="modes" role="group" aria-label="Вариант перевода">\n'
             '    <button type="button" data-set-mode="white">Белый<span class="x"> стих</span></button>\n'
             '    <button type="button" data-set-mode="rhymed">Рифмованный</button>\n'
             '    <button type="button" data-set-mode="both">Оба</button>\n'
             '  </div>\n  %s\n</header>\n' % (rel, c["book"], THEME_BTN))

    o.append('<main>\n<header class="chead">\n  <p class="crumbs">%s · %s. %s</p>\n  <p class="kicker">%s</p>\n'
             % (e(part["ru"]), e(book["ru_num"]), e(book["ru"]), e(head_w)))
    if name_w == name_r:
        o.append("  <h1>%s</h1>\n" % e(name_w))
    else:
        o.append('  <h1 class="two"><span class="w">%s</span><span class="sep" aria-hidden="true"> / </span>'
                 '<span class="r">%s</span></h1>\n' % (e(name_w), e(name_r)))
    if c.get("en"):
        o.append('  <p class="en" lang="en">%s</p>\n' % e(c["en"]))
    o.append('  <div class="dawn" aria-hidden="true"></div>\n</header>\n\n')

    o.append('<article class="poem">\n  <div class="colhead" aria-hidden="true"><span></span>'
             '<span class="w">%s</span><span class="r">%s</span></div>\n' % (VARIANTS[0][2], VARIANTS[1][2]))
    # номер стиха — в data-n, на экран его выводит site.css (::before): в тексте страницы номера нет, чтобы
    # программа чтения вслух не читала «1… 2… 3…» перед стихами
    n = 0
    for sw, sr in zip(tw["stanzas"], tr["stanzas"]):
        o.append('  <div class="stanza">\n')
        for (lw, iw), (lr, ir) in zip(sw, sr):
            n += 1
            cls = "v" + (" m" if n % 5 == 0 else "") + (" first" if n == 1 else "")
            o.append('    <p class="%s" id="v%d"><a class="n" href="#v%d" aria-label="Стих %d" data-n="%d"></a>'
                     '<span class="w%s">%s</span><span class="r%s">%s</span></p>\n'
                     % (cls, n, n, n, n, " i" if iw else "", e(lw), " i" if ir else "", e(lr)))
        o.append("  </div>\n")
    if c.get("foot"):   # сноска первого издания: {"white": "* …", "rhymed": "* …"}
        o.append('  <p class="v fnote"><span class="n"></span><span class="w">%s</span><span class="r">%s</span></p>\n'
                 % tuple(e(c["foot"][k]).replace("\n", "<br>") for k in ("white", "rhymed")))
    if tw["end"]:
        o.append('  <p class="v fin"><span class="n"></span><span class="w">%s</span><span class="r">%s</span></p>\n'
                 % (e(tw["end"]), e(tr["end"])))
    o.append('</article>\n\n')

    prev_c = cantos[i - 1] if i > 0 else None
    next_c = cantos[i + 1] if i + 1 < len(cantos) else None
    o.append('<nav class="pager" aria-label="Песни">\n  %s\n  <a class="up" href="%s#book-%d">Оглавление</a>\n'
             '  %s\n</nav>\n\n' % (nav_link(prev_c, rel, "prev"), rel, c["book"], nav_link(next_c, rel, "next")))

    o.append('<aside class="extra">\n  <p>%d %s. Номер на полях — ссылка на стих.</p>\n'
             % (n_verses, plural(n_verses, "стих", "стиха", "стихов")))
    pdf = data.get("pdf") or {}
    if pdf.get("file"):
        o.append('  <p><a href="%s%s">PDF</a> — %s.</p>\n' % (rel, e(pdf["file"]), e(pdf["covers"])))
    if c.get("compare"):
        links = ", ".join('<a href="%s" rel="noopener">%s</a>' % (e(x["url"]), e(x["label"])) for x in c["compare"])
        o.append("  <p>Для сравнения — другие русские переводы этой песни: %s.</p>\n" % links)
    o.append("</aside>\n</main>\n\n")
    o.append(site_footer())
    o.append(foot(rel))
    return "".join(o), n_verses


def plural(n, one, few, many):
    a, b = n % 10, n % 100
    if a == 1 and b != 11:
        return one
    if 2 <= a <= 4 and not 12 <= b <= 14:
        return few
    return many


# ---------------------------------------------------------------- сборка

def main():
    data = load()
    args = sys.argv[1:]
    if args[:1] == ["--import"]:
        if len(args) != 2:
            fail("--import требует каталог")
        import_sources(data, args[1])
    elif args:
        fail("неизвестные аргументы: %s" % " ".join(args))
    cantos = data["cantos"]

    for old in ROOT.glob("book-*"):
        if old.is_dir():
            shutil.rmtree(old)

    first_line, urls = None, [SITE]
    for i, c in enumerate(cantos):
        if c["status"] != STATUS_DONE:
            continue
        texts = {}
        for key, _, _ in VARIANTS:
            path = ROOT / "text" / c["files"][key]
            if not path.is_file():
                fail("нет файла %s (запусти с --import КАТАЛОГ)" % path)
            texts[key] = parse_md(path)
        w, r = texts["white"], texts["rhymed"]
        shape_w, shape_r = [len(s) for s in w["stanzas"]], [len(s) for s in r["stanzas"]]
        if shape_w != shape_r:
            fail("книга %d, песнь %d: варианты расходятся по стихам или разрывам: %s против %s"
                 % (c["book"], c["canto"], shape_w, shape_r))
        if bool(w["end"]) != bool(r["end"]):
            fail("книга %d, песнь %d: концовка есть только у одного варианта" % (c["book"], c["canto"]))
        for key, t in zip(("white", "rhymed"), ru_titles(c)):
            if t.upper() != texts[key]["title"].upper():
                fail("книга %d, песнь %d: название «%s» в cantos.json не совпадает с заголовком «%s» в %s"
                     % (c["book"], c["canto"], t, texts[key]["title"], c["files"][key]))
        page, n = render_canto(data, cantos, i, texts)
        out = ROOT / canto_dir(c) / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page, encoding="utf-8", newline="\n")
        urls.append(SITE + canto_dir(c))
        if first_line is None:
            first_line = w["stanzas"][0][0][0]
        print("canto  %s  стихов %d" % (canto_dir(c), n))

    pdf = data.get("pdf") or {}
    if pdf.get("file") and not (ROOT / pdf["file"]).is_file():
        fail("нет PDF %s (положи файл или запусти с --import КАТАЛОГ)" % pdf["file"])
    (ROOT / "index.html").write_text(render_index(data, cantos, first_line), encoding="utf-8", newline="\n")
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += ["  <url><loc>%s</loc></url>" % u for u in urls] + ["</urlset>", ""]
    (ROOT / "sitemap.xml").write_text("\n".join(sm), encoding="utf-8", newline="\n")
    (ROOT / ".nojekyll").touch()
    print("index.html, sitemap.xml: страниц %d, переведено %d из %d"
          % (len(urls), len(urls) - 1, len(cantos)))


if __name__ == "__main__":
    main()
