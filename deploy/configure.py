"""Generate private deployment configuration; never overwrite existing secrets."""
import os
import re
import secrets
from pathlib import Path


def main():
    target = Path(__file__).resolve().parents[1] / ".env.lightsail"
    if target.exists():
        raise SystemExit(".env.lightsail already exists. Edit it; do not regenerate DB secrets.")
    host = input("Public hostname (no https://): ").strip().lower()
    email = input("Email for certificate notices: ").strip()
    if not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+"
                        r"[a-z]{2,63}", host):
        raise SystemExit("Enter a public DNS hostname, without a scheme or path.")
    if not re.fullmatch(r"[^\s@#$]+@[^\s@#$]+\.[^\s@#$]+", email):
        raise SystemExit("Enter a valid email address.")
    content = (
        f"SITE_HOST={host}\nACME_EMAIL={email}\n"
        f"SECRET_KEY={secrets.token_hex(32)}\nPOSTGRES_PASSWORD={secrets.token_hex(24)}\n"
    )
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as output:
        output.write(content)
    print("Created .env.lightsail. Keep it private; it contains your database credentials.")


if __name__ == "__main__":
    main()
