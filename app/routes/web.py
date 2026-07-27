from pathlib import Path
from flask import (
    Blueprint, current_app, flash, redirect, render_template,
    request, send_file, url_for
)
from werkzeug.utils import secure_filename
from ..extensions import db
from ..models import Company, IngestionJob, CNAESectorMap, DedupLog
from ..services.import_service import import_file
from ..services.quality import calculate_quality
from ..services.dedup import weak_deduplicate
from ..services.classification import classify_company
from ..services.export_service import (
    export_csv, export_excel, export_sqlite, export_mongodb_jsonl,
    export_qdrant_jsonl, upload_qdrant
)

web_bp = Blueprint("web", __name__)

@web_bp.get("/")
def dashboard():
    quality = calculate_quality()
    jobs = IngestionJob.query.order_by(IngestionJob.started_at.desc()).limit(5).all()
    sector_counts = db.session.query(
        Company.setor_macro, db.func.count(Company.id)
    ).group_by(Company.setor_macro).order_by(db.func.count(Company.id).desc()).all()
    return render_template(
        "dashboard.html",
        quality=quality,
        jobs=jobs,
        sector_counts=sector_counts,
    )

@web_bp.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "POST":
        uploaded = request.files.get("file")
        source_name = request.form.get("source_name", "IMPORTACAO_MANUAL").strip()
        if not uploaded or not uploaded.filename:
            flash("Selecione um arquivo CSV ou XLSX.", "danger")
            return redirect(url_for("web.upload"))

        filename = secure_filename(uploaded.filename)
        path = Path(current_app.config["UPLOAD_FOLDER"]) / filename
        uploaded.save(path)

        try:
            job = import_file(path, source_name)
            flash(
                f"Importação concluída: {job.inserted_rows} inseridos e "
                f"{job.updated_rows} atualizados.",
                "success",
            )
            return redirect(url_for("web.dashboard"))
        except Exception as exc:
            flash(f"Falha na importação: {exc}", "danger")

    return render_template("upload.html")

@web_bp.get("/companies")
def companies():
    query = Company.query
    search = request.args.get("q", "").strip()
    sector = request.args.get("sector", "").strip()

    if search:
        like = f"%{search}%"
        query = query.filter(
            db.or_(
                Company.razao_social.ilike(like),
                Company.nome_fantasia.ilike(like),
                Company.cnpj.ilike(like),
                Company.dominio_principal.ilike(like),
            )
        )
    if sector:
        query = query.filter_by(setor_macro=sector)

    records = query.order_by(Company.razao_social).limit(1000).all()
    sectors = [
        row[0] for row in db.session.query(Company.setor_macro)
        .filter(Company.setor_macro.isnot(None)).distinct().order_by(Company.setor_macro)
    ]
    return render_template(
        "companies.html", companies=records, sectors=sectors,
        search=search, sector=sector
    )

@web_bp.get("/quality")
def quality():
    return render_template(
        "quality.html",
        quality=calculate_quality(),
        dedup_logs=DedupLog.query.order_by(DedupLog.created_at.desc()).limit(50).all(),
    )

@web_bp.post("/deduplicate")
def deduplicate():
    result = weak_deduplicate()
    flash(f"Deduplicação concluída: {result['merged']} registros mesclados.", "success")
    return redirect(url_for("web.quality"))

@web_bp.post("/reclassify")
def reclassify():
    mappings = CNAESectorMap.query.all()
    for company in Company.query.all():
        mapping = None
        for item in mappings:
            if company.cnae_principal and company.cnae_principal.startswith(item.cnae_prefix):
                mapping = item
                break
        classify_company(company, mapping)
    db.session.commit()
    flash("Classificação e score de maturidade recalculados.", "success")
    return redirect(url_for("web.quality"))

@web_bp.route("/mappings", methods=["GET", "POST"])
def mappings():
    if request.method == "POST":
        prefix = request.form.get("cnae_prefix", "").strip()
        sector = request.form.get("setor_macro", "").strip().upper()
        micro = request.form.get("setor_micro", "").strip().upper() or None
        approved = bool(request.form.get("aprovado_po"))

        if not prefix or not sector:
            flash("Informe o prefixo CNAE e o setor macro.", "danger")
        else:
            mapping = CNAESectorMap.query.filter_by(cnae_prefix=prefix).first()
            if not mapping:
                mapping = CNAESectorMap(cnae_prefix=prefix)
                db.session.add(mapping)
            mapping.setor_macro = sector
            mapping.setor_micro = micro
            mapping.aprovado_po = approved
            db.session.commit()
            flash("Mapeamento salvo.", "success")
        return redirect(url_for("web.mappings"))

    items = CNAESectorMap.query.order_by(CNAESectorMap.cnae_prefix).all()
    return render_template("mappings.html", mappings=items)

@web_bp.get("/export/<kind>")
def export(kind):
    exporters = {
        "csv": export_csv,
        "xlsx": export_excel,
        "sqlite": export_sqlite,
        "mongodb": export_mongodb_jsonl,
        "qdrant": export_qdrant_jsonl,
    }
    if kind not in exporters:
        flash("Formato de exportação inválido.", "danger")
        return redirect(url_for("web.dashboard"))
    path = exporters[kind]()
    return send_file(path, as_attachment=True)

@web_bp.post("/qdrant/upload")
def qdrant_upload():
    try:
        total = upload_qdrant()
        flash(f"{total} empresas enviadas ao Qdrant.", "success")
    except Exception as exc:
        flash(f"Falha ao enviar para o Qdrant: {exc}", "danger")
    return redirect(url_for("web.dashboard"))
