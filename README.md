# free-games

Mail diario con los juegos gratis (regalos) de Steam, Epic, GOG, itch.io, IndieGala y más, en escala de grises.

Todo corre en **GitHub Actions** (`.github/workflows/feed.yml`) a las 17:47 (Argentina):
1. Baja la lista de [GamerPower](https://www.gamerpower.com) y las portadas a `data/`.
2. Si hay regalos que todavía no te mandó (`data/sent.json`), te manda el mail desde tu Gmail.

**Configuración (una sola vez):** en *Settings → Secrets and variables → Actions* cargá
`GMAIL_USER` (tu Gmail) y `GMAIL_APP_PASSWORD` (contraseña de aplicación de Google).

**Probar ya:** *Actions → Juegos gratis del día → Run workflow* (tildá "forzar" para recibirlo aunque no haya nuevos).

Vista previa local sin mandar nada: `python juegos.py preview` → `out/preview.html`.
