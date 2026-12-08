#!/usr/bin/env python3
"""free-games: mail diario con los juegos gratis (regalos) del dia, en escala de grises.

Uso (lo corre GitHub Actions todos los dias):
  python juegos.py fetch     # baja GamerPower + portadas -> data/feed.json, data/img/*
  python juegos.py send      # manda el mail si hay regalos nuevos (no enviados antes) y anota data/sent.json
  python juegos.py preview   # arma out/preview.html con las imagenes locales, sin mandar nada

Variables para send: GMAIL_USER, GMAIL_APP_PASSWORD (secretos del repo). Opcional: FORCE_SEND=1.
"""
import datetime as dt, html, io, json, os, re, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "out")
API = "https://www.gamerpower.com/api/giveaways?type=game"
RAW = "https://raw.githubusercontent.com/tomgarro/free-games/main/data/img/"
REPO = "https://github.com/tomgarro/free-games"
FEATURE_DAYS = 10       # destacados: con fecha de cierre o publicados hace <= 10 dias
TZ = dt.timezone(dt.timedelta(hours=-3))
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
DIAS = "lunes martes miércoles jueves viernes sábado domingo".split()


# ---------------- datos ----------------
def fetch():
    import shutil, requests
    from PIL import Image
    shutil.rmtree(os.path.join(DATA, "img"), ignore_errors=True)
    os.makedirs(os.path.join(DATA, "img"), exist_ok=True)
    r = requests.get(API, timeout=30, headers={"User-Agent": "free-games/1.0"})
    r.raise_for_status()
    items = r.json()
    for g in items:
        for kind, key, width in (("big", "image", 1120), ("thumb", "thumbnail", 200)):
            path = os.path.join(DATA, "img", f"{g['id']}_{kind}.jpg")
            try:
                im = Image.open(io.BytesIO(requests.get(g[key], timeout=30).content)).convert("RGB")
                if im.width > width:
                    im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
                im.save(path, "JPEG", quality=82, optimize=True, progressive=True)
            except Exception as e:
                print("sin imagen", g["id"], kind, e, file=sys.stderr)
    feed = {"fetched_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "items": items}
    json.dump(feed, open(os.path.join(DATA, "feed.json"), "w"), ensure_ascii=False, indent=1)
    print(f"ok: {len(items)} juegos")


# ---------------- helpers ----------------
TAIL = r"\s*(?:Key\s*)?(?:Giveaway)?\s*$"

def clean_title(t):
    t = re.sub(r"\s*\([^()]*\)" + TAIL, "", t)
    return re.sub(r"\s+(?:Key\s*)?(?:Giveaway)?$", "", t).strip()

def store_of(g):
    m = re.search(r"\(([^()]*)\)" + TAIL, g["title"])
    if m and m.group(1).lower() not in ("mobile", "rift", "pc"):
        return m.group(1)
    p = [x.strip() for x in g["platforms"].split(",") if x.strip() not in ("PC", "DRM-Free")]
    return p[0] if p else "PC"

def blurb(g):
    """La frase que dice que tipo de juego es ("X is a 2d platformer...")."""
    sents = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", g["description"]).strip())
    for s in sents:
        if re.search(r"\bis an? \b", s) and "free" not in s.lower():
            return s[:170]
    return next((s for s in sents if "free" not in s.lower()), sents[0])[:170]

def parse(s):
    try:
        return dt.datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None

def is_pc(g):
    return any(k in g["platforms"] for k in ("PC", "Steam", "Epic"))

def worth(g):
    w = g.get("worth") or ""
    return "" if w in ("N/A", "") else w

def ends_txt(end, today):
    if not end:
        return "Sin fecha de cierre"
    d = (end.date() - today).days
    if d < 0:  return "Puede haber terminado"
    if d == 0: return "Termina hoy"
    if d == 1: return "Termina mañana"
    return f"Termina en {d} días · {end.day} {MESES[end.month-1][:3]}"

E = html.escape


# ---------------- mail (estilos en linea: Gmail los respeta siempre) ----------------
BG, CARD, LINE = "#0b0b0b", "#151515", "#262626"
TEXT, SOFT, MUTE = "#ededed", "#a3a3a3", "#6b6b6b"
SERIF = "Georgia,'Times New Roman',serif"
SANS = "Helvetica,Arial,sans-serif"

def st(**kw):
    return ";".join(f"{k.replace('_', '-')}:{v}" for k, v in kw.items())

S_KICK = st(font_family=SANS, font_size="11px", font_weight="600", letter_spacing="3px", text_transform="uppercase", color=SOFT)

def build(items, sent, src):
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    local = dt.datetime.now(TZ)
    for g in items:
        g["_pub"], g["_end"] = parse(g["published_date"]), parse(g["end_date"])
        g["_new"] = g["id"] not in sent
    pc = [g for g in items if is_pc(g)]
    other = [g for g in items if not is_pc(g)]
    feat = [g for g in pc if g["_new"] or g["_end"] or (g["_pub"] and (now - g["_pub"]).days <= FEATURE_DAYS)]
    rest = [g for g in pc if g not in feat]
    far = dt.datetime(2999, 1, 1)
    feat.sort(key=lambda g: (not g["_new"], g["_end"] or far))
    rest.sort(key=lambda g: g["_pub"] or far, reverse=True)
    new = [g for g in items if g["_new"]]
    today = local.date()

    def card(g):
        u, t, w = E(g["open_giveaway_url"]), E(clean_title(g["title"])), worth(g)
        badge = (f'<span style="{st(background="#ffffff", color="#000000", font_size="10px", font_weight="700", letter_spacing="2px", padding="3px 7px", border_radius="2px")}">NUEVO</span>&nbsp;&nbsp;'
                 if g["_new"] else "")
        price = (f'<span style="{st(color=MUTE, text_decoration="line-through")}">{E(w)}</span>&nbsp;&nbsp;' if w else "") + \
                f'<span style="{st(color="#ffffff", font_weight="700")}">GRATIS</span>'
        return f'''
<tr><td style="padding:0 0 24px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="{CARD}" style="{st(background=CARD, border=f"1px solid {LINE}", border_radius="10px", border_collapse="separate")}">
<tr><td style="padding:0;line-height:0;font-size:0"><a href="{u}"><img src="{src(g, "big")}" width="598" alt="{t}" style="{st(display="block", width="100%", max_width="100%", height="auto", border="0", border_radius="9px 9px 0 0")}"></a></td></tr>
<tr><td style="padding:22px 24px 24px">
 <div style="{S_KICK};letter-spacing:2px;margin:0 0 10px">{badge}{E(store_of(g))}</div>
 <div style="{st(font_family=SERIF, font_size="26px", line_height="1.2", color=TEXT, margin="0 0 10px")}">{t}</div>
 <div style="{st(font_family=SANS, font_size="14px", line_height="1.55", color=SOFT, margin="0 0 20px")}">{E(blurb(g))}</div>
 <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
  <td style="{st(font_family=SANS, font_size="13px", line_height="1.6", color=SOFT)}">{price}<br><span style="color:{MUTE}">{E(ends_txt(g["_end"], today))}</span></td>
  <td align="right" valign="middle"><a href="{u}" style="{st(display="inline-block", background="#ffffff", color="#000000", font_family=SANS, font_size="12px", font_weight="700", letter_spacing="2px", text_decoration="none", padding="13px 18px", border_radius="4px")}">RECLAMAR&nbsp;&rarr;</a></td>
 </tr></table>
</td></tr></table>
</td></tr>'''

    def row(g):
        u, t, w = E(g["open_giveaway_url"]), E(clean_title(g["title"])), worth(g)
        meta = " · ".join(x for x in (store_of(g), (w + " → gratis") if w else "", ends_txt(g["_end"], today) if g["_end"] else "") if x)
        return f'''
<tr><td style="padding:12px 0;border-top:1px solid {LINE}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
 <td width="100" valign="middle"><a href="{u}"><img src="{src(g, "thumb")}" width="88" alt="" style="{st(display="block", width="88px", height="auto", border="0", border_radius="4px")}"></a></td>
 <td valign="middle"><a href="{u}" style="{st(font_family=SERIF, font_size="17px", line_height="1.3", color=TEXT, text_decoration="none")}">{t}</a>
  <div style="{st(font_family=SANS, font_size="12px", line_height="1.5", color=MUTE, margin_top="3px")}">{E(meta)}</div></td>
 <td width="24" align="right" valign="middle"><a href="{u}" style="{st(font_family=SANS, font_size="16px", color=SOFT, text_decoration="none")}">&rarr;</a></td>
</tr></table></td></tr>'''

    def section(title, sub, body):
        return f'''
<tr><td style="padding:26px 0 16px"><div style="{S_KICK}">{E(title)}</div>
<div style="{st(font_family=SANS, font_size="13px", color=MUTE, margin_top="5px")}">{E(sub)}</div></td></tr>{body}'''

    total = sum(float(re.sub(r"[^\d.]", "", worth(g)) or 0) for g in feat)
    fecha = f"{DIAS[local.weekday()].capitalize()} {local.day} de {MESES[local.month-1]}"
    kicker = f"{len(new)} nuevo{'s' if len(new) != 1 else ''}" if new else "Sin novedades"
    body = section("Destacados", "Nuevos, por tiempo limitado o recién publicados", "".join(card(g) for g in feat)) if feat else ""
    if rest:
        body += section("Siguen gratis", "Regalos viejos que todavía se pueden reclamar", "".join(row(g) for g in rest))
    if other:
        body += section("Otras plataformas", "Celular, VR y consolas", "".join(row(g) for g in other))

    pre = E(", ".join(clean_title(g["title"]) for g in (new or feat)[:4]))
    mail = f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><meta name="supported-color-schemes" content="dark"><title>Juegos gratis</title></head>
<body style="margin:0;padding:0;background:{BG}" bgcolor="{BG}">
<div style="display:none;max-height:0;overflow:hidden;mso-hide:all">{pre}&#8199;&#847;&#8199;&#847;&#8199;&#847;</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="{BG}" style="background:{BG}"><tr><td align="center" style="padding:32px 14px 44px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px">
<tr><td style="padding:4px 0 28px;border-bottom:1px solid {LINE}">
 <div style="{S_KICK};color:{MUTE};letter-spacing:4px">{E(fecha)}</div>
 <div style="{st(font_family=SERIF, font_size="42px", line_height="1.1", color="#ffffff", margin="12px 0 12px")}">Juegos gratis</div>
 <div style="{st(font_family=SANS, font_size="14px", line_height="1.5", color=SOFT)}">{E(kicker)} · {len(items)} regalos activos{f" · destacados por US${total:,.0f}" if total else ""}</div>
</td></tr>
{body}
<tr><td style="{st(padding="28px 0 0", border_top=f"1px solid {LINE}", font_family=SANS, font_size="11px", line_height="1.7", color=MUTE, text_align="center")}">
 Datos de <a href="https://www.gamerpower.com" style="color:{SOFT}">GamerPower.com</a> · <a href="{REPO}" style="color:{SOFT}">free-games</a>
</td></tr>
</table></td></tr></table></body></html>'''

    if new:
        names = [clean_title(g["title"]) for g in new]
        subject = f"🎮 Gratis: {', '.join(names[:2])}" + (f" y {len(names)-2} más" if len(names) > 2 else "")
    else:
        subject = "🎮 Juegos gratis"
    plain = "\n".join(f"- {clean_title(g['title'])} ({store_of(g)}): {g['open_giveaway_url']}" for g in feat + rest + other)
    return subject, mail, plain, new


def load():
    items = json.load(open(os.path.join(DATA, "feed.json")))["items"]
    p = os.path.join(DATA, "sent.json")
    sent = set(json.load(open(p))) if os.path.exists(p) else None
    return items, sent


def preview():
    items, sent = load()
    subject, mail, _, new = build(items, sent or set(), lambda g, k: "../data/img/" + f"{g['id']}_{k}.jpg")
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "preview.html"), "w").write(mail)
    print(f"ok: {subject!r} nuevos={len(new)} -> out/preview.html")


def send():
    import smtplib
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    items, sent = load()
    if sent is None:  # primera vez: todo lo actual cuenta como ya visto
        sent = {g["id"] for g in items}
    subject, mail, plain, new = build(items, sent, lambda g, k: RAW + f"{g['id']}_{k}.jpg")
    user, pwd = os.environ.get("GMAIL_USER"), os.environ.get("GMAIL_APP_PASSWORD")
    force = os.environ.get("FORCE_SEND") == "1"
    if not new and not force:
        print("sin regalos nuevos: no mando nada")
    elif not (user and pwd):
        print("faltan los secretos GMAIL_USER / GMAIL_APP_PASSWORD: no mando nada")
        return
    else:
        msg = MIMEMultipart("alternative")
        msg["Subject"], msg["From"], msg["To"] = subject, f"Juegos gratis <{user}>", user
        msg.attach(MIMEText(plain, "plain", "utf-8"))
        msg.attach(MIMEText(mail, "html", "utf-8"))
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
            s.login(user, pwd)
            s.send_message(msg)
        print(f"mail enviado: {subject!r} ({len(new)} nuevos)")
    # solo se guardan los ids que siguen activos, asi el archivo no crece
    ids = sorted({g["id"] for g in items} & (sent | {g["id"] for g in new}))
    json.dump(ids, open(os.path.join(DATA, "sent.json"), "w"))


if __name__ == "__main__":
    {"fetch": fetch, "send": send, "preview": preview}[sys.argv[1]]()
