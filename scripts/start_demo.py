"""Start isolated Docker demo and print a fresh captain password. Python stdlib only."""
import base64
import os
from pathlib import Path
import secrets
import subprocess
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env.demo"
COMPOSE = ["docker", "compose", "-p", "rollcall-demo", "--env-file", ".env.demo", "-f", "docker-compose.demo.yml"]


def main():
    if not ENV.exists():
        # Keep these values stable across restarts so existing demo rows can be decrypted.
        config = {
            "SECRET_KEY": secrets.token_hex(32),
            "POSTGRES_USER": "rollcall_demo",
            "POSTGRES_PASSWORD": secrets.token_hex(24),
            "POSTGRES_DB": "rollcall_demo",
            "PHONE_HASH_KEY": secrets.token_hex(32),
            "PHONE_ENC_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
            "SMS_PROVIDER": "mock",
            "GEOCODER": "none",
            "SESSION_COOKIE_SECURE": "false",
            "TRUST_PROXY": "false",
        }
        with ENV.open("x", encoding="utf-8") as out:
            out.write("\n".join(f"{key}={value}" for key, value in config.items()) + "\n")
        if os.name != "nt":
            ENV.chmod(0o600)
    # Ignore shell overrides of the demo database variables; the private file is authoritative.
    child_env = os.environ.copy()
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB", "COMPOSE_PROJECT_NAME", "COMPOSE_FILE"):
        child_env.pop(key, None)
    subprocess.run(COMPOSE + ["up", "-d", "--build"], cwd=ROOT, env=child_env, check=True)
    for _ in range(120):
        try:
            with urlopen("http://127.0.0.1:5001/healthz", timeout=2) as response:
                if response.status == 200:
                    break
        except OSError:
            pass
        time.sleep(2)
    else:
        subprocess.run(COMPOSE + ["logs", "--tail=35", "backend"], cwd=ROOT, env=child_env)
        raise SystemExit("Demo backend did not become ready. Check the Docker logs above.")
    subprocess.run(COMPOSE + ["exec", "-T", "backend", "python", "scripts/seed_demo.py"], cwd=ROOT, env=child_env, check=True)
    print("Open http://localhost:5174/login. Use the credentials printed above.")


if __name__ == "__main__":
    main()
