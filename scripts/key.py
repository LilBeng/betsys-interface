import os
import subprocess
import sys

from py_rizmi import key_fingerprint

if __name__ == "__main__":
    os.makedirs("keys", exist_ok=True)

    command = [
        "rizmi", "keys", "generate",
        "--private-out", "keys/private_key.pem",
        "--public-out", "keys/public_key.pem"
    ]

    try:
        result = subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace"
        )
        print("Success!")
        if result.stdout:
            print(result.stdout)

        with open("keys/public_key.pem", "r", encoding="utf-8") as f:
            public_key_pem = f.read()

        fingerprint = key_fingerprint(public_key_pem)
        with open("keys/public_key_finger.txt", "w", encoding="utf-8") as f:
            f.write(fingerprint)

    except subprocess.CalledProcessError as e:
        print("Error:", e.stderr)
        sys.exit(1)
    except FileNotFoundError:
        print("Package 'rizmi' not found")
        sys.exit(1)
