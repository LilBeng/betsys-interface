import os
import subprocess
import uuid


def issue_license(
        private_key_path: str,
        output_path: str,
        client: str,
        license_id: str,
        hwid: str,
        exp_days: int = 365,
        features: list = None
):
    os.makedirs("licenses", exist_ok=True)

    command = [
        "rizmi", "license", "issue",
        "--private-key", private_key_path,
        "--output", output_path,
        "--client", client,
        "--license-id", license_id,
        "--hwid", hwid,
        "--exp-days", str(exp_days),
    ]

    if features:
        for feat in features:
            command.extend(["--features", feat])

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True
        )
        print(f"Success: {output_path}")
        if result.stdout:
            print(result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error:", e.stderr)
        return False
    except FileNotFoundError:
        print("Package 'rizmi' not found")
        return False


if __name__ == "__main__":
    _hwid = "d8c92b3a336f44f17078243a551c21806fb607d1e05a9bebe7a77f1f65155924"
    _client = "Test"
    _days = 7
    issue_license(
        private_key_path="keys/private_key.pem",
        output_path=f"licenses/{_client}-license-{_days}.lic",
        client=_client,
        license_id=str(uuid.uuid4()),
        hwid=_hwid,
        exp_days=_days,
        features=["billing", "reports"]
    )
