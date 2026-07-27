import csv
import io
import zipfile
from datetime import datetime
from pathlib import Path
import requests
from .base import ConnectorError

class TrancoConnector:
    source_code = "TRANCO"
    latest_url = "https://tranco-list.eu/top-1m.csv.zip"
    latest_id_url = "https://tranco-list.eu/top-1m-id"

    def __init__(self, download_dir, timeout=120):
        self.download_dir = Path(download_dir) / "tranco"
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout

    def download_latest(self):
        session = requests.Session()
        list_id_response = session.get(self.latest_id_url, timeout=30)
        list_id_response.raise_for_status()
        list_id = list_id_response.text.strip()

        target = self.download_dir / f"tranco-{list_id}.csv.zip"
        if not target.exists() or target.stat().st_size == 0:
            temp = target.with_suffix(".part")
            with session.get(self.latest_url, timeout=self.timeout, stream=True) as response:
                response.raise_for_status()
                with temp.open("wb") as output:
                    for chunk in response.iter_content(1024 * 1024):
                        if chunk:
                            output.write(chunk)
            temp.replace(target)
        return target, list_id

    def rows(self, path):
        try:
            with zipfile.ZipFile(path) as archive:
                names = [name for name in archive.namelist() if not name.endswith("/")]
                if not names:
                    raise ConnectorError("Arquivo Tranco vazio.")
                with archive.open(names[0]) as raw:
                    text = io.TextIOWrapper(raw, encoding="utf-8", newline="")
                    for row in csv.reader(text):
                        if len(row) >= 2:
                            yield int(row[0]), row[1].strip().lower()
        except zipfile.BadZipFile as exc:
            raise ConnectorError("Arquivo Tranco inválido.") from exc
