"""Regression tests for the current public /chat API contract.

POST /chat accepts question/conversationId and is intentionally available to guests.
Authenticated conversation-history endpoints remain private.
"""


def test_chat_without_gemini_key_returns_grounded_fallback(client):
    resp = client.post("/chat", json={"question": "ما حكم المادة 1 من القانون المدني؟"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["conversationId"]
    assert isinstance(body["answer"], dict)
    assert body["answer"]["disclaimer"]


def test_chat_creates_and_reuses_guest_conversation(client):
    first = client.post("/chat", json={"question": "ما هو نظام الإيجار في مصر؟"})
    assert first.status_code == 200, first.text
    conv_id = first.json()["conversationId"]
    assert conv_id

    second = client.post(
        "/chat",
        json={"question": "وما هي المدة القانونية؟", "conversationId": conv_id},
    )
    assert second.status_code == 200, second.text
    assert second.json()["conversationId"] == conv_id


def test_chat_rejects_missing_question(client):
    resp = client.post("/chat", json={"message": "test"})
    assert resp.status_code == 422


def test_conversation_history_requires_auth(client):
    resp = client.get("/conversations")
    assert resp.status_code == 401


def test_chat_includes_reviewed_library_source_in_fallback(client):
    from app.database import SessionLocal
    from app.models.library_catalog import LibraryAsset, LibraryTextChunk

    with SessionLocal.begin() as db:
        asset = LibraryAsset(
            provider="google_drive",
            external_file_id="chat-citation-example",
            title="قانون العمل رقم ١٤ لسنة ٢٠٢٥",
            source_url="https://example.org/gazette.pdf",
            category="legislation",
            review_status="verified",
            rights_status="cleared",
        )
        db.add(asset)
        db.flush()
        db.add(LibraryTextChunk(
            asset_id=asset.id,
            chunk_index=0,
            page_start=5,
            text="مقتطف تجريبي عن تاريخ تطبيق قانون العمل",
            verified=True,
        ))
    resp = client.post("/chat", json={"question": "متى بدأ تطبيق قانون العمل رقم 14 لسنة 2025؟"})
    assert resp.status_code == 200, resp.text
    sources = resp.json()["answer"]["answerSources"]
    assert "مقتطف تجريبي" in resp.json()["answer"]["explanation"]
    source = next(s for s in sources if s["sourceUrl"] == "https://example.org/gazette.pdf")
    assert source["status"] == "verified"
    assert source["lawName"].endswith("(ص. 5)")


def test_literal_civil_article_does_not_call_gemini(client, monkeypatch):
    from app.database import SessionLocal
    from app.models.library_catalog import LibraryAsset, LibraryTextChunk
    from app.services import chat_service

    with SessionLocal.begin() as db:
        asset = LibraryAsset(
            provider="official", external_file_id="egypt-civil-131-1948-article-599",
            title="القانون المدني — المادة 599", source_url="https://example.org/civil.pdf#page=48",
            category="legislation", review_status="verified", rights_status="cleared",
        )
        db.add(asset)
        db.flush()
        db.add(LibraryTextChunk(
            asset_id=asset.id, chunk_index=0, page_start=48,
            text="الفقرة الأولى\nالفقرة الثانية", verified=True,
        ))

    def unexpected_call(*args, **kwargs):
        raise AssertionError("A literal article request must not call Gemini")

    monkeypatch.setattr(chat_service, "generate_answer", unexpected_call)
    result = client.post("/chat", json={"question": "ما نص المادة ٥٩٩ من القانون المدني؟"})
    assert result.status_code == 200
    answer = result.json()["answer"]
    assert answer["explanation"] == "الفقرة الأولى\nالفقرة الثانية"
    assert [source["articleNumber"] for source in answer["answerSources"]] == ["599"]


def test_chat_releases_database_transaction_before_gemini(client, monkeypatch):
    from app.services import chat_service

    original_search = chat_service.hybrid_search
    db_session = None

    def capture_session(db, *args, **kwargs):
        nonlocal db_session
        db_session = db
        return original_search(db, *args, **kwargs)

    def generate(*args, **kwargs):
        assert db_session is not None
        assert not db_session.in_transaction()
        return '{"explanation":"رد تجريبي"}'

    monkeypatch.setattr(chat_service, "hybrid_search", capture_session)
    monkeypatch.setattr(chat_service, "generate_answer", generate)
    result = client.post("/chat", json={"question": "تم فصلي من عملي، ماذا أفعل؟"})
    assert result.status_code == 200
    assert result.json()["answer"]["explanation"] == "رد تجريبي"


def test_model_reference_without_source_is_not_marked_verified():
    from app.rag.postprocess import finalize_answer

    answer = finalize_answer({
        "relevantLegalTexts": [{
            "articleNumber": "69", "lawName": "قانون العمل",
            "sourceUrl": "https://example.org/unconfirmed", "status": "verified",
        }],
        "preliminaryApplication": "يمكن تقديم الطلب. أمامك 30 يوم للاستئناف.",
        "possibleProcedures": ["قدّم الاستئناف خلال 30 يوم."],
    }, [])
    assert answer["relevantLegalTexts"] == []
    assert answer["preliminaryApplication"] == "يمكن تقديم الطلب."
    assert answer["possibleProcedures"] == []


def test_grounded_practical_questions_return_steps_without_gemini(client, monkeypatch):
    from app.services import chat_service

    examples = (
        (
            "صاحب الشقة عايز يطردني قبل ما العقد يخلص",
            "المادتان 147 و598",
            "https://www.eta.gov.eg/sites/default/files/2024-10/law-131-1948.pdf",
            None,
        ),
        (
            "اترفدت من الشغل من غير ما أعرف السبب، أعمل إيه؟",
            "المادة 148",
            "https://portal.eta.gov.eg/sites/default/files/2026-03/law.no_.14.of_.2025.pdf#page=63",
            "148",
        ),
    )

    def unexpected_call(*args, **kwargs):
        raise AssertionError("The supported practical scenario must skip Gemini")

    monkeypatch.setattr(chat_service, "generate_answer", unexpected_call)

    for question, title, url, number in examples:
        source = {
            "id": "curated-source", "title": title, "source_url": url, "article_number": number,
            "category": "legislation", "page_start": 63 if number else None,
            "text": "نص مراجع طويل. " * 60, "extraction_method": "reviewed_transcription",
        }
        monkeypatch.setattr(chat_service, "search_verified_library", lambda *args, **kwargs: [source])
        result = client.post("/chat", json={"question": question})
        assert result.status_code == 200
        answer = result.json()["answer"]
        assert len(answer["possibleProcedures"]) == 3
        assert all("\n" in step for step in answer["possibleProcedures"])
        assert "\n\n" in answer["explanation"]
        assert answer["answerSources"][0]["sourceUrl"] == url
        assert answer["relevantLegalTexts"][0]["excerpt"] == source["text"]
        assert answer["relevantLegalTexts"][0]["textType"] == "transcription"
