import io

from pypdf import PdfReader


def extract_pages(pdf_bytes: bytes, doc_id: str) -> list[tuple[int, str]]:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    info = reader.metadata

    pdf_metadata = {
        "title": info.title if info else None,
        "author": info.author if info else None,
        "subject": info.subject if info else None,
        "keywords": info.get("/Keywords") if info else None,
        "creator": info.creator if info else None,
        "producer": info.producer if info else None,
        "creation_date": (
            info.creation_date.isoformat()
            if info and info.creation_date else None
        ),
        "modification_date": (
            info.modification_date.isoformat()
            if info and info.modification_date else None
        ),
        "page_count": len(reader.pages),
    }
    print("pdf metadata....................", pdf_metadata)

    return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
