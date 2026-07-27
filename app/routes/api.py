from flask import Blueprint, jsonify, request
from ..extensions import db
from ..models import Company
from ..services.quality import calculate_quality
from ..services.classification import classify_company

api_bp = Blueprint("api", __name__)

@api_bp.get("/health")
def health():
    return jsonify({"status": "ok"})

@api_bp.get("/quality")
def quality():
    return jsonify(calculate_quality())

@api_bp.get("/companies")
def companies():
    limit = min(int(request.args.get("limit", 100)), 1000)
    offset = max(int(request.args.get("offset", 0)), 0)
    records = Company.query.order_by(Company.razao_social).offset(offset).limit(limit).all()
    return jsonify({
        "count": len(records),
        "items": [record.as_dict() for record in records],
    })

@api_bp.get("/companies/<company_id>")
def company_detail(company_id):
    company = db.get_or_404(Company, company_id)
    return jsonify(company.as_dict())

@api_bp.post("/companies/<company_id>/reclassify")
def company_reclassify(company_id):
    company = db.get_or_404(Company, company_id)
    classify_company(company)
    db.session.commit()
    return jsonify(company.as_dict())
