import os
import time
from datetime import datetime
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app
from app.extensions import db
from app.models import CollectionJob
from app.collectors.rfb import RFBCollector

def truthy(value):
    return str(value or "").strip().lower() in {"1", "true", "yes", "sim", "on"}

def run_sync(app):
    reference = os.getenv("RFB_AUTO_REFERENCE", "").strip() or None
    limit = int(os.getenv("RFB_AUTO_LIMIT", "10000"))
    uf = os.getenv("RFB_AUTO_UF", "").strip().upper() or None
    prefixes = [
        item.strip()
        for item in os.getenv("RFB_AUTO_CNAE_PREFIXES", "62,63,47,64,65,66,49,52,53,85,86").split(",")
        if item.strip()
    ]
    include_simples = truthy(os.getenv("RFB_AUTO_INCLUDE_SIMPLES", "false"))

    with app.app_context():
        job = CollectionJob(
            job_type="RFB_OPEN_DATA",
            status="RUNNING",
            parameters={
                "reference": reference,
                "limit": limit,
                "uf": uf,
                "cnae_prefixes": prefixes,
                "include_simples": include_simples,
                "scheduled": True,
            },
            started_at=datetime.utcnow(),
            progress_message="Sincronização agendada iniciada.",
        )
        db.session.add(job)
        db.session.commit()

        try:
            collector = RFBCollector(
                app.config["RFB_CNPJ_BASE_URL"],
                app.config["DOWNLOAD_DIR"],
                app.config["RFB_DOWNLOAD_TIMEOUT"],
            )
            collector.collect(
                job, reference=reference, limit=limit, uf=uf,
                cnae_prefixes=prefixes, include_simples=include_simples,
            )
            job.status = "SUCCESS"
        except Exception as exc:
            db.session.rollback()
            job = db.session.get(CollectionJob, job.id)
            job.status = "FAILED"
            job.errors = [str(exc)]
            job.progress_message = str(exc)
        finally:
            job.finished_at = datetime.utcnow()
            db.session.commit()

def main():
    app = create_app()
    run_once = truthy(os.getenv("RFB_SYNC_RUN_ONCE", "false"))
    interval_days = max(1, int(os.getenv("RFB_SYNC_INTERVAL_DAYS", "30")))

    while True:
        run_sync(app)
        if run_once:
            break
        time.sleep(interval_days * 24 * 60 * 60)

if __name__ == "__main__":
    main()
