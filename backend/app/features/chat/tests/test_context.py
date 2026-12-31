import json
from uuid import uuid4

from app.features.chat.context import construct_conversation_prompt
from app.features.chat.retrieval.types import RetrievedChunk


def test_evidence_holds_the_text_once_without_internal_metadata():
    chunk = RetrievedChunk(
        chunk_id=uuid4(),
        document_id=uuid4(),
        page_number=3,
        content="Casual: 12 days",
        metadata={
            "section_title": "6. Leave",
            "embed_text": "Casual: 12 days",
            "document_strategy": {"document_type": "employee_policy"},
        },
        document_title="Policy",
        relevance_score=0.9,
    )

    prompt = construct_conversation_prompt(
        current_query="How many?", history=[], retrieved_chunks=[chunk]
    )

    evidence = json.loads(prompt.messages[-2].content.split("\n", 1)[1])
    assert evidence["untrusted_document_evidence"] == [
        {
            "source_id": "S1",
            "document_title": "Policy",
            "page_number": 3,
            "section_title": "6. Leave",
            "text": "Casual: 12 days",
        }
    ]
    assert "How many?" in prompt.messages[-1].content
    assert prompt.source_references["S1"].chunk_id == chunk.chunk_id
