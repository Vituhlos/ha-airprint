"""Optional dedicated CUPS administrator, adapted from bbc8282/ha-airprint.

Disabled by default. Never put passwords in arguments or log them.
"""
import json
import pwd
import subprocess
import sys

USER = "print"


def configure(options):
    password = options.get("cups_admin_password") or ""
    if not isinstance(password, str):
        raise ValueError("Invalid CUPS administrator password")
    try:
        pwd.getpwnam(USER)
        exists = True
    except KeyError:
        exists = False
    if not password:
        if exists:
            subprocess.run(["usermod", "--lock", USER], check=True)
        return False
    if len(password) < 12 or len(password) > 256 or any(c in password for c in "\r\n\x00"):
        if exists:
            subprocess.run(["usermod", "--lock", USER], check=True)
        raise ValueError("CUPS administrator password must contain 12–256 characters and no line breaks or NUL")
    if exists:
        subprocess.run(["usermod", "--lock", USER], check=True)
    else:
        subprocess.run(["useradd", "--no-create-home", "--shell", "/usr/sbin/nologin", USER], check=True)
    subprocess.run(["usermod", "--append", "--groups", "lpadmin", USER], check=True)
    subprocess.run(["chpasswd"], input=USER + ":" + password + "\n", text=True, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


if __name__ == "__main__":
    try:
        with open(sys.argv[1], encoding="utf-8") as stream:
            enabled = configure(json.load(stream))
    except (OSError, ValueError, subprocess.SubprocessError):
        print("[airprint] CUPS administrator configuration failed", file=sys.stderr)
        sys.exit(1)
    print("[airprint] CUPS web administrator " + ("enabled" if enabled else "disabled"))
