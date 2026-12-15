"""Tests for the provider client, against a fake server (httpx.MockTransport). No internet, no API key.

Each test gives the client a small function that plays the server: it receives the request and returns
whatever response the test needs, for example "429 the first time, then success".
"""

import json
import math

import httpx
import pytest

from app.deadline import Deadline
from app.providers import EMBED_BATCH_SIZE, OpenAICompatClient, ProviderError

KEY = "test-key-not-real"


def vectors_reply(request: httpx.Request, dim: int = 3) -> httpx.Response:
    texts = json.loads(request.content)["input"]
    # Return the items in reverse order, to check that the client sorts them back by "index".
    data = [{"index": i, "embedding": [float(i + 1)] * dim} for i in range(len(texts))]
    return httpx.Response(200, json={"data": list(reversed(data))})


def make_client(handler, max_retries: int = 2):
    waits: list[float] = []
    client = OpenAICompatClient("https://fake.example/v1/", KEY, timeout_s=5, max_retries=max_retries,
                                transport=httpx.MockTransport(handler), sleep=waits.append)
    return client, waits


def test_embed_sends_key_in_header_and_returns_vectors_in_order():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["Authorization"]
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return vectors_reply(request)

    client, _ = make_client(handler)
    vectors = client.embed(["a", "b"], model="m", dim=3)

    assert vectors == [[1.0, 1.0, 1.0], [2.0, 2.0, 2.0]]
    assert seen["auth"] == f"Bearer {KEY}"
    assert KEY not in seen["url"]  # the key never goes in the URL
    assert seen["url"] == "https://fake.example/v1/embeddings"
    assert seen["body"] == {"model": "m", "input": ["a", "b"], "dimensions": 3}


def test_embed_splits_into_batches():
    sizes = []

    def handler(request):
        sizes.append(len(json.loads(request.content)["input"]))
        return vectors_reply(request)

    client, _ = make_client(handler)
    vectors = client.embed([f"t{i}" for i in range(120)], model="m", dim=3)

    assert sizes == [EMBED_BATCH_SIZE, EMBED_BATCH_SIZE, 20]
    assert len(vectors) == 120


def test_429_then_success_retries():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, json={"error": {"message": "quota"}})
        return vectors_reply(request)

    client, waits = make_client(handler)

    assert len(client.embed(["a"], model="m", dim=3)) == 1
    assert len(calls) == 2
    assert len(waits) == 1 and 0 <= waits[0] <= 1  # first backoff is random between 0 and 1 second


def test_retry_after_header_is_respected():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(503, headers={"Retry-After": "7"})
        return vectors_reply(request)

    client, waits = make_client(handler)
    client.embed(["a"], model="m", dim=3)

    assert waits == [7.0]


def test_gives_up_after_max_retries():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(500, json={"error": {"message": "boom"}})

    client, waits = make_client(handler, max_retries=2)

    with pytest.raises(ProviderError) as err:
        client.embed(["a"], model="m", dim=3)

    assert len(calls) == 3  # 1 try + 2 retries
    assert len(waits) == 2
    assert err.value.status == 500
    assert "after 3 attempt(s)" in str(err.value) and "boom" in str(err.value)


def test_400_is_not_retried():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(400, json=[{"error": {"message": "bad model"}}])  # Gemini's list-wrapped error

    client, waits = make_client(handler)

    with pytest.raises(ProviderError) as err:
        client.embed(["a"], model="m", dim=3)

    assert len(calls) == 1 and waits == []
    assert err.value.status == 400 and "bad model" in str(err.value)


def test_timeout_is_retried_then_reported():
    def handler(request):
        raise httpx.ReadTimeout("too slow", request=request)

    client, waits = make_client(handler, max_retries=1)

    with pytest.raises(ProviderError) as err:
        client.embed(["a"], model="m", dim=3)

    assert len(waits) == 1
    assert "ReadTimeout" in str(err.value)
    assert err.value.status is None


def test_error_message_never_contains_key_or_url():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "API key not valid"}})

    client, _ = make_client(handler)

    with pytest.raises(ProviderError) as err:
        client.embed(["a"], model="m", dim=3)

    assert KEY not in str(err.value) and "fake.example" not in str(err.value)


def test_wrong_number_of_vectors_is_an_error():
    client, _ = make_client(lambda r: httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0]}]}))

    with pytest.raises(ProviderError, match="sent 2 texts but got 1"):
        client.embed(["a", "b"], model="m", dim=1)


def test_short_vector_is_an_error():
    client, _ = make_client(lambda r: vectors_reply(r, dim=2))

    with pytest.raises(ProviderError, match="expected 3 numbers"):
        client.embed(["a"], model="m", dim=3)


def test_long_vector_is_shortened_and_rescaled():
    # The provider ignored "dimensions" and sent 4 numbers; we keep the first 2 and rescale to length 1.
    client, _ = make_client(lambda r: httpx.Response(200, json={"data": [{"index": 0, "embedding": [3, 4, 9, 9]}]}))

    [vector] = client.embed(["a"], model="m", dim=2)

    assert vector == pytest.approx([0.6, 0.8])
    assert math.isclose(math.hypot(*vector), 1.0)


def test_chat_returns_message_text():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "Namaste"}}],
                                         "usage": {"prompt_tokens": 32, "completion_tokens": 19}})

    client, _ = make_client(handler)
    reply = client.chat([{"role": "user", "content": "hi"}], model="chat-m", max_tokens=50, reasoning_effort="low")

    assert (reply.text, reply.prompt_tokens, reply.completion_tokens) == ("Namaste", 32, 19)
    assert seen["url"].endswith("/chat/completions")
    assert seen["body"]["max_tokens"] == 50 and seen["body"]["model"] == "chat-m"
    assert seen["body"]["reasoning_effort"] == "low"


def test_chat_without_usage_or_reasoning_effort():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    client, _ = make_client(handler)

    assert client.chat([{"role": "user", "content": "hi"}], model="m").prompt_tokens == 0
    assert "reasoning_effort" not in seen["body"]


# --- deadline: one time budget for the whole question. make_client uses a 5 s timeout per try.

class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def test_deadline_shortens_the_timeout_of_a_try():
    seen = []

    def handler(request):
        seen.append(request.extensions["timeout"]["read"])
        return vectors_reply(request)

    client, _ = make_client(handler)
    clock = FakeClock()
    client.embed(["a"], model="m", dim=3, deadline=Deadline(3, clock))  # 3 s left: less than the usual 5
    client.embed(["a"], model="m", dim=3, deadline=Deadline(30, clock))
    client.embed(["a"], model="m", dim=3)  # the loader: no deadline

    assert seen == [3.0, 5.0, 5.0]


def test_no_retry_when_a_full_try_no_longer_fits():
    clock, calls = FakeClock(), []

    def handler(request):
        calls.append(1)
        clock.now += 5  # this try used its whole timeout
        raise httpx.ReadTimeout("too slow", request=request)

    client, waits = make_client(handler)

    with pytest.raises(ProviderError, match="no time left for another try"):
        client.chat([{"role": "user", "content": "hi"}], model="m", deadline=Deadline(9, clock))

    assert len(calls) == 1 and waits == []  # 4 s left, a try may need 5


def test_quick_failure_is_still_retried_within_the_deadline():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(503) if len(calls) == 1 else vectors_reply(request)

    client, _ = make_client(handler)
    client.embed(["a"], model="m", dim=3, deadline=Deadline(30, FakeClock()))

    assert len(calls) == 2


def test_long_retry_after_does_not_keep_a_user_waiting():
    client, waits = make_client(lambda r: httpx.Response(429, headers={"Retry-After": "30"}))

    with pytest.raises(ProviderError) as err:
        client.embed(["a"], model="m", dim=3, deadline=Deadline(30, FakeClock()))

    assert waits == [] and err.value.status == 429


def test_nothing_is_sent_when_the_time_is_over():
    calls = []
    client, _ = make_client(lambda r: calls.append(1) or vectors_reply(r))

    with pytest.raises(ProviderError, match="no time left"):
        client.embed(["a"], model="m", dim=3, deadline=Deadline(0, FakeClock()))

    assert calls == []
