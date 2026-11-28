"""Install pinned vendor libraries locally; run once with npm available."""
from pathlib import Path
import shutil, subprocess, tempfile
root = Path(__file__).resolve().parents[1] / 'app/static/vendor'
with tempfile.TemporaryDirectory() as tmp:
    npm = shutil.which('npm') or shutil.which('npm.cmd')
    if not npm:
        raise SystemExit('Install Node.js/npm or ask a teammate for the vendor assets.')
    subprocess.run([npm, 'install', '--ignore-scripts', '--prefix', tmp, 'htmx.org@2.0.4', 'leaflet@1.9.4'], check=True)
    mods = Path(tmp) / 'node_modules'
    shutil.copy2(mods / 'htmx.org/dist/htmx.min.js', root / 'htmx.min.js')
    shutil.copy2(mods / 'htmx.org/LICENSE', root / 'htmx-LICENSE')
    shutil.copytree(mods / 'leaflet/dist', root / 'leaflet', dirs_exist_ok=True)
    shutil.copy2(mods / 'leaflet/LICENSE', root / 'leaflet/LICENSE')
