"""Langfuse mit dem Hintergrund verbinden (einmalig, im Terminal ausführen: „Langfuse verbinden.cmd“).

Fragt Adresse und Schlüsselpaar ab (die Schlüssel werden beim Tippen nicht angezeigt), prüft die Verbindung nur lesend und speichert alles
verschlüsselt (Windows-DPAPI, nur für dieses Konto lesbar) unter %LOCALAPPDATA%\\Horizont\\langfuse.bin. Der Hintergrund übernimmt den Zugang
innerhalb einer halben Minute, ohne Neustart.   Adresse auch als Argument:  python langfuse_verbinden.py http://host:3100
Zugang wieder löschen:  python langfuse_verbinden.py --loeschen
"""
from __future__ import annotations
import getpass
import json
import ssl
import sys

import langfuse as lf


def ask(q: str, default: str = "") -> str:
    a = input(q).strip()
    return a or default


def main() -> int:
    if "--loeschen" in sys.argv:
        lf.clear_access(); print("Langfuse-Zugang gelöscht. Der Hintergrund zeigt keine KI-Läufe mehr an."); return 0
    print(__doc__.split("\n\n")[0], "\n")
    if lf.win32crypt is None: print("pywin32 fehlt (nötig für die Verschlüsselung)."); return 1
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    url = (args[0] if args else ask("Adresse von Langfuse, z. B. http://192.0.2.10:3000 : ")).strip().rstrip("/")      # Adresse auch als Argument: langfuse_verbinden.py http://host:3100
    if not url.lower().startswith(("http://", "https://")): print("Die Adresse muss mit http:// oder https:// beginnen."); return 1
    acc = {"url": url, "pk": "", "sk": "", "pin": ""}
    # 1) erreichbar? (Health-Abfrage braucht keine Schlüssel)
    try:
        st, _, body = lf.call(acc, "/api/public/health", auth=False)
    except ssl.SSLCertVerificationError:
        fp = lf.cert_fingerprint(url)
        print("\nDas Zertifikat des Servers stammt nicht von einer bekannten Stelle (vermutlich selbst ausgestellt).")
        print("SHA-256-Fingerabdruck:", ":".join(fp[i:i + 2] for i in range(0, len(fp), 2)).upper())
        if ask("Genau diesem Zertifikat künftig vertrauen? [j/N] ").lower() not in ("j", "ja", "y"): print("Abgebrochen."); return 1
        acc["pin"] = fp
        st, _, body = lf.call(acc, "/api/public/health", auth=False)
    except Exception as e:
        print(f"\nKeine Verbindung zu {url}: {type(e).__name__}. Läuft Langfuse, und bist du im richtigen Netz (VPN)?"); return 1
    if st != 200: print(f"\nUnter dieser Adresse antwortet kein Langfuse (Status {st})."); return 1
    try: ver = json.loads(body).get("version", "?")
    except Exception: ver = "?"
    print(f"Langfuse gefunden (Version {ver}).\n")
    # 2) Schlüssel (Eingabe unsichtbar)
    print("Die Schlüssel findest du in Langfuse unter Projekt → Einstellungen → API Keys. Am besten ein eigenes Schlüsselpaar nur dafür anlegen:")
    print("Langfuse-Schlüssel dürfen auch schreiben, der Hintergrund liest aber nur – ein eigenes Paar kannst du jederzeit widerrufen.\n")
    acc["pk"] = getpass.getpass("Public Key (pk-lf-…): ").strip()
    acc["sk"] = getpass.getpass("Secret Key (sk-lf-…): ").strip()
    if not acc["pk"] or not acc["sk"]: print("Beide Schlüssel sind nötig."); return 1
    # 3) Anmeldung und Lesbarkeit prüfen (es wird nichts davon ausgegeben außer dem Projektnamen)
    try:
        st, _, body = lf.call(acc, "/api/public/projects")
    except Exception as e:
        print(f"\nAnmeldung nicht möglich: {type(e).__name__}"); return 1
    if st in (401, 403): print("\nLangfuse lehnt die Schlüssel ab (falsch kopiert oder aus einem anderen Projekt/Server?)."); return 1
    if st == 200:
        try: print(f"Angemeldet für Projekt: {json.loads(body)['data'][0]['name']}")
        except Exception: print("Angemeldet.")
    ok = False
    for path, q in (("/api/public/v2/observations", {"fields": "basic", "limit": 1}), ("/api/public/observations", {"limit": 1})):
        try: ok = lf.call(acc, path, q)[0] == 200
        except Exception: ok = False
        if ok: break
    if not ok: print("Beobachtungen lassen sich mit diesen Schlüsseln nicht lesen."); return 1
    lf.save_access(acc["url"], acc["pk"], acc["sk"], acc["pin"])
    print(f"\nFertig. Zugang verschlüsselt gespeichert ({lf.ACCESS}).\nSobald ein KI-Lauf arbeitet, erscheint er oben in der Mitte des Hintergrunds.")
    return 0


if __name__ == "__main__":
    try: sys.exit(main())
    except (KeyboardInterrupt, EOFError): print("\nAbgebrochen."); sys.exit(1)
