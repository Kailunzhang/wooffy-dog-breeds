"""Small standard-library client shared by the editorial pipelines."""
import json
import time
import urllib.error
import urllib.request

URL = "https://api.openai.com/v1/responses"
DEFAULT_MODEL = "gpt-4.1-mini"


def request(key, model, system, user, limit, *, search_limit=0, timeout=180):
    if not key or not key.strip():
        raise RuntimeError("Missing OPENAI_API_KEY")
    body = dict(model=model, instructions=system, input=user,
                max_output_tokens=limit, store=False)
    if search_limit:
        body.update(tools=[{"type": "web_search", "user_location": {
            "type": "approximate", "country": "US", "timezone": "America/Los_Angeles"}}],
            tool_choice="required", max_tool_calls=search_limit,
            include=["web_search_call.action.sources"])
    else:
        body["instructions"] += "\nReturn only a JSON object."
        body["text"] = {"format": {"type": "json_object"}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
        "Authorization": "Bearer " + key.strip(), "Content-Type": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            if attempt == 3 or (exc.code not in (408, 409, 429) and exc.code < 500):
                raise RuntimeError(f"OpenAI HTTP {exc.code}") from None
            retry = exc.headers.get("Retry-After", "") if exc.headers else ""
            time.sleep(min(90, int(retry)) if retry.isdigit() else 3 * 2 ** attempt)
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise RuntimeError("OpenAI connection failed") from None
            time.sleep(3 * 2 ** attempt)


def text_of(response):
    if response.get("status") != "completed":
        raise RuntimeError("OpenAI response incomplete or failed")
    parts = [part for item in response.get("output", []) if item["type"] == "message"
             for part in item.get("content", [])]
    if any(p["type"] == "refusal" for p in parts):
        raise RuntimeError("Model refused request")
    text = "".join(p["text"] for p in parts if p["type"] == "output_text")
    if not text.strip():
        raise RuntimeError("Empty model response")
    return text

