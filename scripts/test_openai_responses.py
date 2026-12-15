import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import openai_responses as client
import geo_citation_audit as audit


def message(text, annotations=None):
    return {"type": "message", "content": [{"type": "output_text", "text": text,
                                            "annotations": annotations or []}]}


def test_request_contract():
    mock = MagicMock()
    mock.__enter__.return_value.read.return_value = b'{"status":"completed"}'
    with patch("urllib.request.urlopen", return_value=mock) as post:
        for searches in [0, 3]:
            client.request("dummy", "gpt-4.1-mini", "role", "question", 123, search_limit=searches)
            req = post.call_args.args[0]
            assert req.full_url == "https://api.openai.com/v1/responses"
            assert req.get_header("Authorization") == "Bearer dummy"
            data = json.loads(req.data)
            assert data["store"] is False and data["max_output_tokens"] == 123
            if searches:
                assert data["tools"][0]["type"] == "web_search"
                assert data["max_tool_calls"] == 3
                assert data["include"] == ["web_search_call.action.sources"]
            else:
                assert data["text"]["format"]["type"] == "json_object"


def test_search_distinguishes_sources_and_citations():
    source = {"url": "https://thewooffy.com/blogs/dog-breeds/a"}
    ref = {"url": "https://other.test/", "type": "url_citation"}
    raw = {"status": "completed", "output": [
        {"type": "web_search_call", "status": "completed",
         "action": {"query": "dogs", "sources": [source, source]}},
        message("answer", [ref, ref])]}
    row = audit.parse_answer(raw)
    assert row["site_in_results"] and not row["site_cited"]
    assert row["usage"]["web_search_requests"] == 1
    assert len(row["cited"]) == len(row["results"]) == 1
    assert row["search_queries"] == ["dogs"]


@pytest.mark.parametrize("status,items", [
    ("failed", [message("x")]), ("incomplete", [message("x")]),
    ("completed", []), ("completed", [{"type": "message", "content": [{"type": "refusal"}]}])])
def test_unusable_output(status, items):
    with pytest.raises(RuntimeError):
        client.text_of({"status": status, "output": items})


def test_no_fabricated_audits():
    with pytest.raises(RuntimeError):
        audit.parse_answer({"status": "completed", "output": [message("no search")]})
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        client.request("", "model", "", "test", 100)

