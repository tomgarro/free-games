#!/usr/bin/env python3
"""Juegos gratis del dia -> mail HTML en escala de grises.

Uso:
  python3 juegos.py fetch    # (GitHub Actions) baja GamerPower + portadas -> data/feed.json, data/img/*
  python3 juegos.py render   # (tarea diaria) arma out/mail.html y out/send.json (usa out/es.json si existe)
out/es.json (opcional) = {"<id>": "descripcion corta en espanol", ...}
"""
import datetime as dt, hashlib, html, io, json, os, re, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "out")
API = "https://www.gamerpower.com/api/giveaways?type=game"
NEW_HOURS = 26          # "nuevo" = publicado en las ultimas 26 h
FEATURE_DAYS = 10       # destacados: con fecha de cierre o publicados hace <= 10 dias
TZ = dt.timezone(dt.timedelta(hours=-3))
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
DIAS = "lunes martes miércoles jueves viernes sábado domingo".split()

# ---------- datos ----------
def fetch():
    import requests
    from PIL import Image
    import shutil
    shutil.rmtree(os.path.join(DATA, "img"), ignore_errors=True)
    os.makedirs(os.path.join(DATA, "img"), exist_ok=True)
    r = requests.get(API, timeout=30, headers={"User-Agent": "juegos-gratis/1.0"})
    r.raise_for_status()
    items = r.json()
    for g in items:
        for kind, key, width in (("big", "image", 560), ("thumb", "thumbnail", 200)):
            path = os.path.join(DATA, "img", f"{g['id']}_{kind}.jpg")
            try:
                b = requests.get(g[key], timeout=30).content
                im = Image.open(io.BytesIO(b)).convert("RGB")
                h = round(im.height * width / im.width)
                im.resize((width, h), Image.LANCZOS).save(path, "JPEG", quality=82, optimize=True, progressive=True)
            except Exception as e:
                print("sin imagen", g["id"], kind, e, file=sys.stderr)
    feed = {"fetched_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "items": items}
    json.dump(feed, open(os.path.join(DATA, "feed.json"), "w"), ensure_ascii=False, indent=1)
    print(f"ok: {len(items)} juegos")

# ---------- helpers ----------
def clean_title(t):
    t = re.sub(r"\s*\((?:[^()]*)\)\s*(?:Key\s*)?(?:Giveaway)?\s*$", "", t)
    return re.sub(r"\s+(?:Key\s*)?(?:Giveaway)?$", "", t).strip()

def store_of(g):
    m = re.search(r"\(([^()]*)\)\s*(?:Key\s*)?(?:Giveaway)?\s*$", g["title"])
    if m and m.group(1).lower() not in ("mobile", "rift", "pc"):
        return m.group(1)
    p = [x.strip() for x in g["platforms"].split(",") if x.strip() not in ("PC", "DRM-Free")]
    return p[0] if p else "PC"

def parse(s):
    try:
        return dt.datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None

def is_pc(g):
    return "PC" in g["platforms"] or "Steam" in g["platforms"] or "Epic" in g["platforms"]

def ends_txt(end, now):
    if not end:
        return "Sin fecha de cierre"
    d = (end.date() - now.date()).days
    if d < 0:  return "Puede haber terminado"
    if d == 0: return "Termina hoy"
    if d == 1: return "Termina mañana"
    return f"Termina en {d} días · {end.day} {MESES[end.month-1][:3]}"

E = html.escape

# ---------- mail ----------
C = dict(bg="#0b0b0b", card="#151515", line="#262626", text="#ededed", soft="#a3a3a3", mute="#6b6b6b", white="#ffffff")
SERIF = "Georgia,'Times New Roman',serif"
SANS = "-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"

def render():
    os.makedirs(OUT, exist_ok=True)
    feed = json.load(open(os.path.join(DATA, "feed.json")))
    items = feed["items"]
    age_h = (dt.datetime.now(dt.timezone.utc) - dt.datetime.strptime(feed["fetched_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)).total_seconds() / 3600
    es = {}
    p = os.path.join(OUT, "es.json")
    if os.path.exists(p):
        es = {str(k): v for k, v in json.load(open(p)).items()}
    now = dt.datetime.now(TZ).replace(tzinfo=None) + dt.timedelta(hours=3)  # GamerPower ~UTC
    local = dt.datetime.now(TZ)
    att, cid = [], {}

    def img(gid, kind):
        path = os.path.join(DATA, "img", f"{gid}_{kind}.jpg")
        if not os.path.exists(path):
            return None
        key = (gid, kind)
        if key not in cid:
            sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
            cid[key] = f"cid:att{len(att)}"
            att.append({"content": f"sha256:{sha}:{path}", "filename": f"{gid}_{kind}.jpg", "mimeType": "image/jpeg", "inline": True})
        return cid[key]

    for g in items:
        g["_pub"], g["_end"] = parse(g["published_date"]), parse(g["end_date"])
        g["_new"] = bool(g["_pub"] and (now - g["_pub"]).total_seconds() < NEW_HOURS * 3600)
        g["_desc"] = es.get(str(g["id"])) or re.split(r"(?<=[.!?])\s", g["description"].strip())[0][:160]

    pc = [g for g in items if is_pc(g)]
    other = [g for g in items if not is_pc(g)]
    feat = [g for g in pc if g["_end"] or (g["_pub"] and (now - g["_pub"]).days <= FEATURE_DAYS)]
    rest = [g for g in pc if g not in feat]
    far = dt.datetime(2999, 1, 1)
    feat.sort(key=lambda g: (not g["_new"], g["_end"] or far))
    rest.sort(key=lambda g: g["_pub"] or far, reverse=True)
    new = [g for g in items if g["_new"]]

    def worth(g):
        w = g.get("worth") or ""
        return "" if w in ("N/A", "") else w

    def card(g):
        src = img(g["id"], "big")
        badge = (f'<span style="display:inline-block;background:{C["white"]};color:#000;font:700 10px {SANS};'
                 f'letter-spacing:2px;padding:4px 8px;border-radius:2px;margin-right:8px">NUEVO</span>') if g["_new"] else ""
        w = worth(g)
        price = (f'<span style="color:{C["mute"]};text-decoration:line-through">{E(w)}</span>'
                 f'&nbsp;&nbsp;<span style="color:{C["white"]};font-weight:700">GRATIS</span>') if w else \
                f'<span style="color:{C["white"]};font-weight:700">GRATIS</span>'
        pic = (f'<a href="{E(g["open_giveaway_url"])}"><img src="{src}" width="560" alt="{E(clean_title(g["title"]))}" '
               f'style="display:block;width:100%;max-width:560px;height:auto;border:0;border-radius:6px 6px 0 0"></a>') if src else ""
        return f'''
<tr><td style="padding:0 0 22px">
 <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{C["card"]};border:1px solid {C["line"]};border-radius:8px">
  <tr><td>{pic}</td></tr>
  <tr><td style="padding:20px 22px 22px">
   <div style="font:600 11px {SANS};letter-spacing:2px;text-transform:uppercase;color:{C["soft"]};margin-bottom:8px">{badge}{E(store_of(g))}</div>
   <div style="font:400 24px/1.25 {SERIF};color:{C["text"]};margin-bottom:8px">{E(clean_title(g["title"]))}</div>
   <div style="font:400 14px/1.55 {SANS};color:{C["soft"]};margin-bottom:16px">{E(g["_desc"])}</div>
   <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
    <td style="font:400 13px/1.5 {SANS};color:{C["soft"]}">{price}<br><span style="color:{C["mute"]}">{E(ends_txt(g["_end"], now))}</span></td>
    <td align="right" style="vertical-align:middle"><a href="{E(g["open_giveaway_url"])}" style="display:inline-block;background:{C["white"]};color:#000;font:700 13px {SANS};letter-spacing:1px;text-decoration:none;padding:12px 18px;border-radius:4px">RECLAMAR&nbsp;→</a></td>
   </tr></table>
  </td></tr>
 </table>
</td></tr>'''

    def row(g):
        src = img(g["id"], "thumb")
        pic = f'<img src="{src}" width="88" alt="" style="display:block;width:88px;height:auto;border:0;border-radius:4px">' if src else ""
        w = worth(g)
        meta = " · ".join(x for x in (store_of(g), (w + " → gratis") if w else "", ends_txt(g["_end"], now) if g["_end"] else "") if x)
        return f'''
<tr><td style="padding:12px 0;border-top:1px solid {C["line"]}">
 <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
  <td width="100" style="vertical-align:middle"><a href="{E(g["open_giveaway_url"])}">{pic}</a></td>
  <td style="vertical-align:middle;padding-left:4px">
   <a href="{E(g["open_giveaway_url"])}" style="font:400 16px/1.3 {SERIF};color:{C["text"]};text-decoration:none">{E(clean_title(g["title"]))}</a>
   <div style="font:400 12px/1.5 {SANS};color:{C["mute"]};margin-top:3px">{E(meta)}</div>
  </td>
  <td width="24" align="right" style="vertical-align:middle;font:400 16px {SANS};color:{C["mute"]}"><a href="{E(g["open_giveaway_url"])}" style="color:{C["soft"]};text-decoration:none">→</a></td>
 </tr></table>
</td></tr>'''

    def section(title, sub, body):
        return f'''
<tr><td style="padding:14px 0 14px">
 <div style="font:600 11px {SANS};letter-spacing:3px;text-transform:uppercase;color:{C["soft"]}">{E(title)}</div>
 {f'<div style="font:400 13px {SANS};color:{C["mute"]};margin-top:4px">{E(sub)}</div>' if sub else ""}
</td></tr>{body}'''

    total_worth = sum(float(re.sub(r"[^\d.]", "", worth(g)) or 0) for g in feat)
    fecha = f"{DIAS[local.weekday()].capitalize()} {local.day} de {MESES[local.month-1]}"
    kicker = f"{len(new)} nuevo{'s' if len(new) != 1 else ''} hoy" if new else "Sin novedades hoy"
    body = section("Destacados", "Por tiempo limitado o recién publicados", "".join(card(g) for g in feat)) if feat else ""
    if rest:
        body += section("Siguen gratis", "Regalos viejos que todavía se pueden reclamar", "".join(row(g) for g in rest))
    if other:
        body += section("Otras plataformas", "Celular, VR y consolas", "".join(row(g) for g in other))

    mail = f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark light"><meta name="supported-color-schemes" content="dark light"><title>Juegos gratis</title></head>
<body style="margin:0;padding:0;background:{C["bg"]}">
<div style="display:none;max-height:0;overflow:hidden">{E(", ".join(clean_title(g["title"]) for g in (new or feat)[:4]))}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{C["bg"]}"><tr><td align="center" style="padding:28px 14px 40px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px">
 <tr><td style="padding:6px 0 26px;border-bottom:1px solid {C["line"]}">
  <div style="font:600 11px {SANS};letter-spacing:4px;text-transform:uppercase;color:{C["mute"]}">{E(fecha)}</div>
  <div style="font:400 38px/1.1 {SERIF};color:{C["white"]};margin:10px 0 10px">Juegos gratis</div>
  <div style="font:400 14px/1.5 {SANS};color:{C["soft"]}">{E(kicker)} · {len(items)} regalos activos{f" · destacados por US${total_worth:,.0f}" if total_worth else ""}</div>
 </td></tr>
 <tr><td style="height:18px"></td></tr>
 {body}
 <tr><td style="padding:26px 0 0;border-top:1px solid {C["line"]};font:400 11px/1.6 {SANS};color:{C["mute"]};text-align:center">
  Datos de <a href="https://www.gamerpower.com" style="color:{C["soft"]}">GamerPower.com</a> · Reclamá antes de que cierre cada oferta.
 </td></tr>
</table></td></tr></table></body></html>'''

    if new:
        names = [clean_title(g["title"]) for g in new]
        subject = f"🎮 Gratis hoy: {', '.join(names[:2])}" + (f" y {len(names)-2} más" if len(names) > 2 else "")
    else:
        subject = f"🎮 Juegos gratis · {len(feat)} destacados"
    open(os.path.join(OUT, "mail.html"), "w").write(mail)
    json.dump({"subject": subject, "new": len(new), "feed_age_hours": round(age_h, 1), "attachments": att,
               "plain": "\n".join(f"- {clean_title(g['title'])} ({store_of(g)}): {g['open_giveaway_url']}" for g in feat + rest + other)},
              open(os.path.join(OUT, "send.json"), "w"), ensure_ascii=False, indent=1)
    print(f"ok: asunto={subject!r} nuevos={len(new)} antiguedad_lista={age_h:.1f}h destacados={len(feat)} adjuntos={len(att)} bytes_html={len(mail)}")

if __name__ == "__main__":
    {"fetch": fetch, "render": render}[sys.argv[1]]()
