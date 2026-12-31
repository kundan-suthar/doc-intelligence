import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from app.database import get_session
from app.features.auth.dependencies import get_current_user
from app.main import app


@pytest.fixture
def client():
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    result.mappings.return_value.one_or_none.return_value = None
    session = MagicMock(execute=AsyncMock(return_value=result))
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=uuid4())
    yield TestClient(app)
    app.dependency_overrides.clear()


def _encrypted_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.encrypt("secret")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


@pytest.mark.parametrize(
    ("data", "detail"),
    [
        (b"%PDF-1.4 junk", "Invalid or corrupted PDF"),
        (_encrypted_pdf(), "Encrypted PDFs are not supported"),
    ],
)
def test_unusable_pdf_returns_422(client, data, detail):
    response = client.post(
        "/documents/", files={"file": ("a.pdf", data, "application/pdf")}
    )

    assert response.status_code == 422
    assert response.json()["detail"] == detail


def test_status_of_unknown_document_returns_404(client):
    assert client.get(f"/documents/status/{uuid4()}").status_code == 404
