from pathlib import Path
import pandas as pd
from .base import AdapterResult, SourceAdapter

class FileSourceAdapter(SourceAdapter):
    """Adaptador para bases oficiais ou complementares recebidas em CSV/XLSX."""

    def __init__(self, source_name="ARQUIVO_PUBLICO"):
        self.source_name = source_name

    def collect(self, path, **kwargs):
        file_path = Path(path)
        try:
            if file_path.suffix.lower() == ".csv":
                frame = pd.read_csv(file_path, dtype=str, sep=None, engine="python")
            elif file_path.suffix.lower() in {".xlsx", ".xls"}:
                frame = pd.read_excel(file_path, dtype=str)
            else:
                raise ValueError("Formato não suportado")
            return AdapterResult(
                source_name=self.source_name,
                records=frame.fillna("").to_dict(orient="records"),
                metadata={"filename": file_path.name, "rows": len(frame)},
            )
        except Exception as exc:
            return AdapterResult(
                source_name=self.source_name,
                errors=[str(exc)],
                metadata={"filename": file_path.name},
            )
