import configparser
import os
import shutil
import subprocess

from betsys import __version__

licenses = ["LICENSE", "LICENSE.qasync"]
PROJECT_FOLDER = f"Betting System v.{__version__}"
SPEC_FILE = "pysidedeploy.spec"


def get_exec_directory_from_spec(spec_path: str) -> str:
    config = configparser.ConfigParser()
    config.read(spec_path, encoding="utf-8")
    return config.get("app", "exec_directory", fallback=".")


if __name__ == "__main__":
    try:
        subprocess.run(
            ["pyside6-deploy", "run.py", "-f", "--verbose"],
            check=True
        )

        if not os.path.exists(SPEC_FILE):
            raise FileNotFoundError(f"{SPEC_FILE} not found after deployment.")

        actual_output = get_exec_directory_from_spec(SPEC_FILE)

        target_dir = actual_output
        if not os.path.exists(os.path.join(target_dir, PROJECT_FOLDER)):
            for name in os.listdir(actual_output):
                candidate = os.path.join(actual_output, name)
                if os.path.isdir(candidate) and any(
                    f.endswith(".exe") for f in os.listdir(candidate)
                ):
                    target_dir = candidate
                    break

        for lic in licenses:
            shutil.copy2(lic, target_dir)

        print(f"Deployment finished. Licenses copied to: {target_dir}")

        if os.path.exists("build"):
            shutil.rmtree("build", ignore_errors=True)

    except Exception as exception:
        print(f"Error: {exception}")
