"""Knowledge base ingestion into ChromaDB."""

import json
import logging
from pathlib import Path

from .retrieval import get_collection

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent.parent / "data"


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """Split text into chunks by paragraphs/sections, respecting headers."""
    sections = []
    current_section = []
    current_len = 0

    for line in text.split("\n"):
        # Start new chunk at headers or when size exceeded
        if line.startswith("##") and current_section:
            sections.append("\n".join(current_section))
            current_section = [line]
            current_len = len(line)
        else:
            current_section.append(line)
            current_len += len(line)
            if current_len >= chunk_size:
                sections.append("\n".join(current_section))
                # Keep last line as overlap
                current_section = current_section[-1:] if overlap > 0 else []
                current_len = len(current_section[0]) if current_section else 0

    if current_section:
        sections.append("\n".join(current_section))

    return [s.strip() for s in sections if s.strip()]


def _detect_topic(text: str, source: str) -> str:
    text_lower = text.lower()
    if "career" in source or "career" in text_lower:
        return "career_guidance"
    if "love" in source or "love" in text_lower or "relationship" in text_lower:
        return "love_guidance"
    if "spiritual" in source or "meditation" in text_lower or "spiritual" in text_lower:
        return "spiritual_guidance"
    if "vedic" in source or "house" in text_lower or "dasha" in text_lower:
        return "vedic_astrology"
    return "general"


def _detect_zodiac(text: str) -> str:
    zodiacs = [
        "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
        "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
    ]
    found = [z for z in zodiacs if z.lower() in text.lower()]
    return found[0] if len(found) == 1 else "general"


def _detect_planet(text: str) -> str:
    planets = ["Sun", "Moon", "Mars", "Venus", "Mercury", "Jupiter", "Saturn", "Rahu", "Ketu"]
    found = [p for p in planets if p.lower() in text.lower()]
    return found[0] if len(found) == 1 else "general"


def ingest_text_file(filepath: Path):
    """Ingest a .txt file into ChromaDB."""
    collection = get_collection()
    text = filepath.read_text(encoding="utf-8")
    chunks = chunk_text(text)
    source = filepath.stem

    ids, documents, metadatas = [], [], []
    for i, chunk in enumerate(chunks):
        chunk_id = f"{source}_chunk_{i}"
        ids.append(chunk_id)
        documents.append(chunk)
        metadatas.append({
            "source_file": source,
            "topic": _detect_topic(chunk, source),
            "zodiac_sign": _detect_zodiac(chunk),
            "planet": _detect_planet(chunk),
            "chunk_index": i,
        })

    collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
    logger.info(f"Ingested {len(chunks)} chunks from {filepath.name}")


def ingest_json_file(filepath: Path):
    """Ingest a .json file where each key maps to a dict of traits."""
    collection = get_collection()
    data = json.loads(filepath.read_text(encoding="utf-8"))
    source = filepath.stem

    ids, documents, metadatas = [], [], []
    for key, value in data.items():
        if isinstance(value, dict):
            text = f"{key}: " + " ".join(f"{k}: {v}" for k, v in value.items())
        else:
            text = f"{key}: {value}"

        chunk_id = f"{source}_{key.lower().replace(' ', '_')}"
        ids.append(chunk_id)
        documents.append(text)

        # Detect metadata
        zodiac = key if key in [
            "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
            "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
        ] else "general"
        planet = key if key in [
            "Sun", "Moon", "Mars", "Venus", "Mercury", "Jupiter", "Saturn", "Rahu", "Ketu",
        ] else "general"

        topic = _detect_topic(text, source)
        if "zodiac" in source.lower() or "trait" in source.lower():
            topic = "zodiac_traits"
        elif "planet" in source.lower():
            topic = "planetary_impacts"
        elif "nakshatra" in source.lower():
            topic = "nakshatra_info"

        metadatas.append({
            "source_file": source,
            "topic": topic,
            "zodiac_sign": zodiac,
            "planet": planet,
            "chunk_index": 0,
        })

    collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
    logger.info(f"Ingested {len(ids)} entries from {filepath.name}")


def ingest_all():
    """Ingest all data files from the data/ directory."""
    if not DATA_DIR.exists():
        logger.error(f"Data directory not found: {DATA_DIR}")
        return

    count = 0
    for filepath in sorted(DATA_DIR.iterdir()):
        if filepath.suffix == ".txt":
            ingest_text_file(filepath)
            count += 1
        elif filepath.suffix == ".json":
            ingest_json_file(filepath)
            count += 1

    collection = get_collection()
    logger.info(f"Ingestion complete. {count} files processed. Total chunks: {collection.count()}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ingest_all()
