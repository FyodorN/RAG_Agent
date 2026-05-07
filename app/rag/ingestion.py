"""
app/rag/ingestion.py

Загрузка Knowledge Base из knowledge_base/raw/*.txt в память.

Поведение:
  1. Читаем все .txt-файлы из директории (из настройки KNOWLEDGE_BASE_DIR).
  2. Для каждого имени файла берём metadata из явного whitelist FILE_METADATA.
  3. Возвращаем список Document с metadata.

Whitelist (FILE_METADATA) -- ключевая защита:
  Если в knowledge_base/raw появится случайный файл без записи в FILE_METADATA,
  load_knowledge_base() упадёт с KnowledgeBaseError. Это намеренно: лучше
  явная ошибка при старте, чем тихая галлюцинация retrieval'а.

Две точки входа:
  load_knowledge_base(directory) -- принимает явный путь (удобно для тестов).
  load_documents()               -- берёт путь из settings (используется в dependencies.py).
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from app.config import get_settings
from app.core.constants import Country, Topic
from app.core.exceptions import KnowledgeBaseError
from app.core.logging import get_logger
from app.domain.models.document import Document

logger = get_logger(__name__)


# Явный маппинг filename --> metadata.
# Добавить новую страну/тему = добавить запись сюда И в core/constants.py.
FILE_METADATA: Final[dict[str, dict[str, str | None]]] = {
    "general_info.txt": {
        "topic": Topic.GENERAL,
        "country": None,
        "city": None,
    },
    "deadlines.txt": {
        "topic": Topic.DEADLINES,
        "country": None,
        "city": None,
    },
    "benefits.txt": {
        "topic": Topic.BENEFITS,
        "country": None,
        "city": None,
    },
    "germany_rules.txt": {
        "topic": Topic.COUNTRY_RULES,
        "country": Country.GERMANY,
        "city": "berlin",
    },
    "france_rules.txt": {
        "topic": Topic.COUNTRY_RULES,
        "country": Country.FRANCE,
        "city": "paris",
    },
}


def load_knowledge_base(directory: Path) -> list[Document]:
    """
    Загрузить KB из directory.

    Args:
        directory: путь к папке с .txt-файлами базы знаний.

    Returns:
        Список Document с metadata.

    Raises:
        KnowledgeBaseError: папка не найдена, пуста или содержит
            неизвестный файл (не в FILE_METADATA).
    """

    if not directory.exists() or not directory.is_dir():
        raise KnowledgeBaseError(
            f"Knowledge base directory not found: {directory}",
            details={"path": str(directory)},
        )

    txt_files = sorted(directory.glob("*.txt"))
    if not txt_files:
        raise KnowledgeBaseError(
            f"No .txt files in knowledge base: {directory}",
            details={"path": str(directory)},
        )

    documents: list[Document] = []
    for path in txt_files:
        meta = FILE_METADATA.get(path.name)
        if meta is None:
            raise KnowledgeBaseError(
                f"Unknown file in KB: '{path.name}'. "
                "Добавьте запись в FILE_METADATA или удалите файл.",
                details={"file": path.name},
            )

        try:
            content = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise KnowledgeBaseError(
                f"Cannot read {path.name}: {exc}",
                details={"file": path.name},
            ) from exc

        if not content:
            logger.warning("kb_file_empty", extra={"file": path.name})
            continue

        documents.append(
            Document(
                source=path.name,
                topic=str(meta["topic"]),
                country=meta["country"],       # type: ignore[arg-type]
                city=meta["city"],             # type: ignore[arg-type]
                content=content,
            )
        )

    logger.info("kb_loaded", extra={"docs_count": len(documents), "path": str(directory)})
    return documents


def load_documents() -> list[Document]:
    """
    Convenience wrapper: загружает KB из пути, заданного в AppSettings.

    Используется в app/dependencies.py.
    Путь читается из KNOWLEDGE_BASE_DIR (.env) через get_settings()
    """
    settings = get_settings()
    return load_knowledge_base(settings.knowledge_base_dir)


    