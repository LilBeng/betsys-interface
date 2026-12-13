import os
from os import path

from betsys import *


def generate_base_driver_config() -> None:
    os.makedirs("configs", exist_ok=True)

    driver_config = DriverConfig(
        scraper_config=FlashScoreConfig(
            headers={"x-fsign": "SW9D1eZo", "x-Geoip": "1", "user-agent": "AppleWebKit/537.36 (KHTML, like Gecko)"},
            pages=1,
            time_zone=4
        ),
        max_workers=12,
        matches_update_at=Time(hours=1, minutes=30),
        match_update_time=Time(minutes=1, seconds=30),
        match_delete_time=Time(minutes=5),
        teams_update_deadline=Time(minutes=30),
        misfire_grace_time=Time(hours=23)
    )

    multiconfig = MultiDriverConfig(
        configs={
            DriverCode.FOOTBALL: driver_config,
            DriverCode.HOCKEY: driver_config,
            DriverCode.VOLLEYBALL: driver_config
        }
    )

    multiconfig.save(path.join("configs", "driver.cfg"))


if __name__ == "__main__":
    generate_base_driver_config()
