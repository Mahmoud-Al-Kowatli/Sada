"""Read-only view of exported model evaluations. Never serve arbitrary report files."""

import logging
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, ValidationError

Rate = Annotated[float, Field(ge=0, le=1, strict=True)]
Count = Annotated[int, Field(ge=0, strict=True)]
Label = Annotated[str, Field(min_length=1, max_length=160)]


class Condition(BaseModel):
    condition: Label
    eer: Rate
    auc: Rate
    confusion_matrix: tuple[tuple[Count, Count], tuple[Count, Count]]


class Report(BaseModel):
    model_version: Label
    conditions: list[Condition] = Field(min_length=1)


def load_reports(directory: Path) -> list[Report]:
    reports = []
    for path in sorted(directory.glob("*.json")):
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
                continue
            reports.append(Report.model_validate_json(path.read_bytes()))
        except (OSError, ValidationError):
            logging.getLogger(__name__).warning("Skipping unreadable evaluation %s", path.name)
    return reports
