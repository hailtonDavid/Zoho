from pathlib import Path
from datetime import datetime
import json
import sqlite3
import pandas as pd
from flask import current_app
from sklearn.feature_extraction.text import HashingVectorizer
from ..models import Company

def dataframe():
    records = [company.as_dict() for company in Company.query.order_by(Company.razao_social).all()]
    return pd.DataFrame(records)

def export_csv():
    path = Path(current_app.config["EXPORT_FOLDER"]) / "empresas_zeptomail.csv"
    dataframe().to_csv(path, index=False, encoding="utf-8-sig")
    return path

def export_excel():
    path = Path(current_app.config["EXPORT_FOLDER"]) / "empresas_zeptomail.xlsx"
    df = dataframe()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Empresas", index=False)
        ws = writer.book["Empresas"]
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for column_cells in ws.columns:
            max_length = min(50, max(len(str(cell.value or "")) for cell in column_cells) + 2)
            ws.column_dimensions[column_cells[0].column_letter].width = max_length
    return path

def export_sqlite():
    path = Path(current_app.config["EXPORT_FOLDER"]) / "empresas_zeptomail.sqlite"
    if path.exists():
        path.unlink()
    df = dataframe()
    connection = sqlite3.connect(path)
    df.to_sql("empresas", connection, index=False, if_exists="replace")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_empresas_cnpj ON empresas(cnpj)")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_empresas_setor ON empresas(setor_macro)")
    connection.commit()
    connection.close()
    return path

def export_mongodb_jsonl():
    path = Path(current_app.config["EXPORT_FOLDER"]) / "empresas_mongodb.jsonl"
    with path.open("w", encoding="utf-8") as file:
        for company in Company.query.order_by(Company.razao_social).all():
            document = company.as_dict()
            document["_id"] = document.pop("id")
            file.write(json.dumps(document, ensure_ascii=False, default=str) + "\n")
    return path

def company_text(company):
    return " | ".join(filter(None, [
        company.razao_social,
        company.nome_fantasia,
        company.setor_macro,
        company.setor_micro,
        company.descricao_cnae,
        company.dominio_principal,
        " ".join(company.tecnologias_detectadas or []),
    ]))

def qdrant_records():
    companies = Company.query.order_by(Company.razao_social).all()
    texts = [company_text(company) for company in companies]
    vectorizer = HashingVectorizer(
        n_features=384,
        alternate_sign=False,
        norm="l2",
        analyzer="word",
        ngram_range=(1, 2),
    )
    matrix = vectorizer.transform(texts)
    for index, company in enumerate(companies):
        yield {
            "id": company.id,
            "vector": matrix[index].toarray()[0].astype(float).tolist(),
            "payload": company.as_dict(),
            "embedding_model": "sklearn-hashing-vectorizer-384",
        }

def export_qdrant_jsonl():
    path = Path(current_app.config["EXPORT_FOLDER"]) / "empresas_qdrant.jsonl"
    with path.open("w", encoding="utf-8") as file:
        for record in qdrant_records():
            file.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return path

def upload_qdrant():
    from qdrant_client import QdrantClient
    from qdrant_client.models import Distance, VectorParams, PointStruct

    url = current_app.config["QDRANT_URL"]
    if not url:
        raise ValueError("QDRANT_URL não configurada.")

    client = QdrantClient(url=url, api_key=current_app.config["QDRANT_API_KEY"] or None)
    collection = current_app.config["QDRANT_COLLECTION"]

    if not client.collection_exists(collection):
        client.create_collection(
            collection_name=collection,
            vectors_config=VectorParams(size=384, distance=Distance.COSINE),
        )

    batch = []
    total = 0
    for record in qdrant_records():
        batch.append(PointStruct(
            id=record["id"],
            vector=record["vector"],
            payload=record["payload"],
        ))
        if len(batch) >= 100:
            client.upsert(collection_name=collection, points=batch, wait=True)
            total += len(batch)
            batch = []

    if batch:
        client.upsert(collection_name=collection, points=batch, wait=True)
        total += len(batch)

    return total
