# FireWatch frontend preview
Standalone Flask/Jinja prototype based on the supplied reference. Not a production backend. No auth, database, SMS, real locations or live emergency status. Preview routes accept GET only and forms do not submit. The map is an empty preview when vendor assets are present. Privacy copy is provisional.

## Run
`python -m pip install -r requirements.txt`
`python -m flask --app wsgi run`
Open http://127.0.0.1:5000 and http://127.0.0.1:5000/preview/dashboard for the dashboard. Other previews: /preview/groups, /preview/households.

Optional vendor install: `python scripts/install_vendor.py` (requires npm and internet). No CDN runtime dependency. System fonts only.

Tests: `python -m unittest discover -s tests -v`.

## Merge
Do not overwrite the latest team app factory, routes, auth or tests. Compare and merge templates/CSS/assets with Programmer C; replace preview URL endpoints with the agreed authenticated routes and CSRF tokens. Implement protected group ownership, real status data and map geometry before enabling actions. Review CSP compatibility with Leaflet/htmx. Do not deploy preview as a functioning emergency tool.
