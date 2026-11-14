"""Vérification hors ligne d'un jeton TSA (RFC 3161).
Usage : python tools/verify_tsa.py token_b64.txt"""

import base64
import sys


def main(path: str) -> None:
    with open(path, encoding="utf-8") as f:
        token_b64 = f.read().strip()
    try:
        from rfc3161ng import TimeStampResponse

        token = base64.b64decode(token_b64)
        resp = TimeStampResponse(token)
        print("TSA OK")
        print(f"Série : {resp.serial}")
        print(f"Généré le : {resp.gen_time}")
        print(f"Empreinte : {resp.message_imprint.hex()}")
    except Exception as exc:
        print(f"TSA INVALIDE : {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1])
