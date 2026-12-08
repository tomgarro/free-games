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

    # HTML compacto: estilos en <style> (Gmail los respeta) + bgcolor como respaldo.
    def card(g):
        u, t, w = E(g["open_giveaway_url"]), E(clean_title(g["title"])), worth(g)
        src = img(g["id"], "big")
        pic = f'<a href="{u}"><img src="{src}" width="560" alt="{t}" class="hero"></a>' if src else ""
        badge = '<span class="new">NUEVO</span>' if g["_new"] else ""
        price = (f'<s class="m">{E(w)}</s>&nbsp; ' if w else "") + '<b class="w">GRATIS</b>'
        return (f'<tr><td class="gap"><table class="card" bgcolor="{C["card"]}" width="100%" cellpadding="0" cellspacing="0">'
                f'<tr><td>{pic}</td></tr><tr><td class="in"><div class="k">{badge}{E(store_of(g))}</div>'
                f'<div class="t">{t}</div><div class="d">{E(g["_desc"])}</div>'
                f'<table width="100%" cellpadding="0" cellspacing="0"><tr><td class="p">{price}<br><span class="m">{E(ends_txt(g["_end"], now))}</span></td>'
                f'<td align="right"><a href="{u}" class="btn">RECLAMAR&nbsp;→</a></td></tr></table></td></tr></table></td></tr>')

    def row(g):
        u, t, w = E(g["open_giveaway_url"]), E(clean_title(g["title"])), worth(g)
        src = img(g["id"], "thumb")
        meta = " · ".join(x for x in (store_of(g), (w + " → gratis") if w else "", ends_txt(g["_end"], now) if g["_end"] else "") if x)
        pic = f'<img src="{src}" width="88" alt="" class="th">' if src else ""
        return (f'<tr><td class="row"><a href="{u}" class="rl"><table width="100%" cellpadding="0" cellspacing="0"><tr>'
                f'<td width="100">{pic}</td><td><div class="rt">{t}</div><div class="rm">{E(meta)}</div></td>'
                f'<td width="20" class="ar">→</td></tr></table></a></td></tr>')

    def section(title, sub, body):
        return f'<tr><td class="sec"><div class="sh">{E(title)}</div><div class="ss">{E(sub)}</div></td></tr>{body}'

    total_worth = sum(float(re.sub(r"[^\d.]", "", worth(g)) or 0) for g in feat)
    fecha = f"{DIAS[local.weekday()].capitalize()} {local.day} de {MESES[local.month-1]}"
    kicker = f"{len(new)} nuevo{'s' if len(new) != 1 else ''} hoy" if new else "Sin novedades hoy"
    body = section("Destacados", "Por tiempo limitado o recién publicados", "".join(card(g) for g in feat)) if feat else ""
    if rest:
        body += section("Siguen gratis", "Regalos viejos que todavía se pueden reclamar", "".join(row(g) for g in rest))
    if other:
        body += section("Otras plataformas", "Celular, VR y consolas", "".join(row(g) for g in other))

    css = (f'body,.bg{{margin:0;padding:0;background:{C["bg"]}}}'
           f'.wrap{{padding:28px 14px 40px}}.box{{max-width:600px}}'
           f'.hd{{padding:6px 0 26px;border-bottom:1px solid {C["line"]}}}'
           f'.date,.k,.sh{{font:600 11px {SANS};letter-spacing:3px;text-transform:uppercase;color:{C["soft"]}}}.date{{color:{C["mute"]}}}'
           f'.h1{{font:400 38px/1.1 {SERIF};color:{C["white"]};margin:10px 0}}'
           f'.sub,.d{{font:400 14px/1.55 {SANS};color:{C["soft"]}}}'
           f'.sec{{padding:24px 0 14px}}.ss{{font:400 13px {SANS};color:{C["mute"]};margin-top:4px}}'
           f'.gap{{padding:0 0 22px}}.card{{border:1px solid {C["line"]};border-radius:8px;background:{C["card"]}}}'
           f'.hero{{display:block;width:100%;max-width:560px;height:auto;border:0;border-radius:7px 7px 0 0}}'
           f'.in{{padding:20px 22px 22px}}.k{{letter-spacing:2px;margin-bottom:8px}}'
           f'.new{{background:#fff;color:#000;font-weight:700;font-size:10px;padding:4px 8px;border-radius:2px;margin-right:8px}}'
           f'.t{{font:400 24px/1.25 {SERIF};color:{C["text"]};margin-bottom:8px}}.d{{margin-bottom:16px}}'
           f'.p{{font:400 13px/1.5 {SANS};color:{C["soft"]}}}.m{{color:{C["mute"]}}}.w{{color:#fff}}'
           f'.btn{{display:inline-block;background:#fff;color:#000!important;font:700 13px {SANS};letter-spacing:1px;text-decoration:none;padding:12px 18px;border-radius:4px}}'
           f'.row{{padding:12px 0;border-top:1px solid {C["line"]}}}.rl{{text-decoration:none;display:block}}'
           f'.th{{display:block;width:88px;height:auto;border:0;border-radius:4px}}'
           f'.rt{{font:400 16px/1.3 {SERIF};color:{C["text"]}}}.rm{{font:400 12px/1.5 {SANS};color:{C["mute"]};margin-top:3px}}'
           f'.ar{{font:400 16px {SANS};color:{C["soft"]};text-align:right}}'
           f'.ft{{padding:26px 0 0;border-top:1px solid {C["line"]};font:400 11px/1.6 {SANS};color:{C["mute"]};text-align:center}}.ft a{{color:{C["soft"]}}}')
    pre = E(", ".join(clean_title(g["title"]) for g in (new or feat)[:4]))
    worth_txt = f" · destacados por US${total_worth:,.0f}" if total_worth else ""
    mail = (f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="color-scheme" content="dark"><style>{css}</style></head><body bgcolor="{C["bg"]}">'
            f'<div style="display:none;max-height:0;overflow:hidden">{pre}</div>'
            f'<table class="bg" bgcolor="{C["bg"]}" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" class="wrap">'
            f'<table class="box" width="100%" cellpadding="0" cellspacing="0">'
            f'<tr><td class="hd"><div class="date">{E(fecha)}</div><div class="h1">Juegos gratis</div>'
            f'<div class="sub">{E(kicker)} · {len(items)} regalos activos{worth_txt}</div></td></tr>'
            f'{body}<tr><td class="ft">Datos de <a href="https://www.gamerpower.com">GamerPower.com</a> · Reclamá antes de que cierre cada oferta.</td></tr>'
            f'</table></td></tr></table></body></html>')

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
