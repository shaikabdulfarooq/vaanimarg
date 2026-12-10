
import os
import time
import urllib.request
from pathlib import Path

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "https://github.com/shaikabdulfarooq/vaanimarg/releases/download/db-v1/india_places.db"
)

DB_PATH = Path(
    os.getenv(
        "INDIA_PLACES_DB_PATH",
        "/data/india_master/india_places.db"
    )
)


def valid_database(path):
    if not path.exists() or path.stat().st_size == 0:
        return False

    with open(path, "rb") as file:
        return file.read(16) == b"SQLite format 3\x00"


def download_database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    if valid_database(DB_PATH):
        print(f"Database already available: {DB_PATH}")
        return

    temp_path = DB_PATH.with_suffix(".db.part")

    if temp_path.exists():
        temp_path.unlink()

    for attempt in range(1, 4):
        try:
            print(f"Downloading India Places database: attempt {attempt}/3")

            request = urllib.request.Request(
                DATABASE_URL,
                headers={"User-Agent": "VaaniMarg"}
            )

            with urllib.request.urlopen(request, timeout=120) as response:
                with open(temp_path, "wb") as output:
                    while True:
                        chunk = response.read(8 * 1024 * 1024)

                        if not chunk:
                            break

                        output.write(chunk)

            if not valid_database(temp_path):
                raise ValueError("Downloaded file is not a valid SQLite database")

            os.replace(temp_path, DB_PATH)

            print("India Places database downloaded successfully.")
            print(f"Database location: {DB_PATH}")
            print(f"Database size: {DB_PATH.stat().st_size / (1024**2):.2f} MB")

            return

        except Exception as error:
            print(f"Download failed: {error}")

            if temp_path.exists():
                temp_path.unlink()

            if attempt == 3:
                raise RuntimeError(
                    "Could not download India Places database."
                ) from error

            time.sleep(10)


if __name__ == "__main__":
    download_database()
