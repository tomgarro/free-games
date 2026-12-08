# free-games

Mail diario con los juegos gratis (regalos) de Steam, Epic, GOG, itch.io, IndieGala y más.

- **GitHub Actions** (`.github/workflows/feed.yml`) corre todos los días a las 16:35 (Argentina): baja la lista de [GamerPower](https://www.gamerpower.com) y las portadas a `data/`.
- **Tarea programada de Claude** a las 17:47: lee `data/`, arma el mail en escala de grises (`python juegos.py render`) y lo manda solo si hay regalos nuevos.

Para forzar una actualización: pestaña **Actions → Actualizar lista de juegos gratis → Run workflow**.

Datos de GamerPower.com.
