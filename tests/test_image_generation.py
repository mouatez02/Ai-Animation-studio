import pytest

from app.models.image_generation import ImageGenerationRequest
from app.services.image_generation import _patch_workflow


def test_patch_workflow_replaces_positive_and_negative_prompts():
    request = ImageGenerationRequest(
        prompt="A cartoon fox in a forest",
        negative_prompt="watermark",
        workflow={
            "10": {"class_type": "CLIPTextEncode", "inputs": {"text": "old positive"}},
            "11": {"class_type": "CLIPTextEncode", "inputs": {"text": "old negative"}},
        },
        positive_node_id="10",
        negative_node_id="11",
    )

    result = _patch_workflow(request)

    assert result["10"]["inputs"]["text"] == "A cartoon fox in a forest"
    assert result["11"]["inputs"]["text"] == "watermark"
    assert request.workflow["10"]["inputs"]["text"] == "old positive"


def test_patch_workflow_rejects_missing_prompt_node():
    request = ImageGenerationRequest(
        prompt="A cartoon fox",
        workflow={"10": {"inputs": {"text": "old"}}},
        positive_node_id="99",
    )

    with pytest.raises(ValueError, match="not found"):
        _patch_workflow(request)


def test_patch_workflow_rejects_missing_text_input():
    request = ImageGenerationRequest(
        prompt="A cartoon fox",
        workflow={"10": {"inputs": {"clip": ["1", 0]}}},
        positive_node_id="10",
    )

    with pytest.raises(ValueError, match="Input 'text'"):
        _patch_workflow(request)


class _FakeResponse:
    def __init__(self, payload=None):
        self._payload = payload or {}

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _BlockingComfyClient:
    def __init__(self, *, delete_fails=False):
        import asyncio

        self.wait_forever = asyncio.Event()
        self.calls = []
        self.delete_fails = delete_fails

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url, json):
        self.calls.append(("POST", url, json))
        if url.endswith("/prompt"):
            return _FakeResponse({"prompt_id": "owned-prompt-123"})
        if url.endswith("/queue"):
            if self.delete_fails:
                raise RuntimeError("queue deletion unavailable")
            return _FakeResponse()
        raise AssertionError(f"unexpected POST URL: {url}")

    async def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        await self.wait_forever.wait()
        raise AssertionError("cancelled polling must not resume")


@pytest.mark.parametrize("delete_fails", [False, True])
def test_generate_image_cancellation_deletes_only_its_queued_prompt(
    monkeypatch, delete_fails
):
    import asyncio
    import app.services.image_generation as image_generation

    client = _BlockingComfyClient(delete_fails=delete_fails)
    monkeypatch.setattr(
        image_generation.httpx,
        "AsyncClient",
        lambda **kwargs: client,
    )
    request = ImageGenerationRequest(
        prompt="A cartoon fox",
        workflow={"10": {"inputs": {"text": "old"}}},
        positive_node_id="10",
        server_url="http://comfy.test:8188",
    )

    async def run_and_cancel():
        task = asyncio.create_task(image_generation.generate_image(request))
        for _ in range(20):
            if any(call[1].endswith("/history/owned-prompt-123") for call in client.calls):
                break
            await asyncio.sleep(0)
        else:
            raise AssertionError("generation did not reach history polling")
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run_and_cancel())

    queue_deletes = [
        call for call in client.calls
        if call[0] == "POST" and call[1].endswith("/queue")
    ]
    assert queue_deletes == [
        ("POST", "http://comfy.test:8188/queue", {"delete": ["owned-prompt-123"]})
    ]
    assert not any(
        call[0] == "POST" and call[1].endswith("/interrupt")
        for call in client.calls
    )


def test_generate_image_cancellation_during_submit_removes_only_matching_pending_prompt(
    monkeypatch,
):
    import asyncio
    import app.services.image_generation as image_generation

    class _SubmitRaceClient:
        def __init__(self):
            self.calls = []
            self.submit_started = asyncio.Event()
            self.block_submit = asyncio.Event()
            self.client_id = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json):
            self.calls.append(("POST", url, json))
            if url.endswith("/prompt"):
                self.client_id = json["client_id"]
                self.submit_started.set()
                await self.block_submit.wait()
                return _FakeResponse({"prompt_id": "late-prompt"})
            if url.endswith("/queue"):
                return _FakeResponse()
            raise AssertionError(f"unexpected POST URL: {url}")

        async def get(self, url, **kwargs):
            self.calls.append(("GET", url, kwargs))
            if url.endswith("/queue"):
                return _FakeResponse({
                    "queue_pending": [
                        [1, "owned-pending", {}, {"client_id": self.client_id}, []],
                        [2, "other-pending", {}, {"client_id": "another-client"}, []],
                    ]
                })
            raise AssertionError(f"unexpected GET URL: {url}")

    client = _SubmitRaceClient()
    monkeypatch.setattr(
        image_generation.httpx,
        "AsyncClient",
        lambda **kwargs: client,
    )
    request = ImageGenerationRequest(
        prompt="A cartoon fox",
        workflow={"10": {"inputs": {"text": "old"}}},
        positive_node_id="10",
        server_url="http://comfy.test:8188",
    )

    async def run_and_cancel():
        task = asyncio.create_task(image_generation.generate_image(request))
        await asyncio.wait_for(client.submit_started.wait(), timeout=1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run_and_cancel())

    queue_reads = [
        call for call in client.calls
        if call[0] == "GET" and call[1].endswith("/queue")
    ]
    queue_deletes = [
        call for call in client.calls
        if call[0] == "POST" and call[1].endswith("/queue")
    ]
    assert len(queue_reads) == 1
    assert queue_deletes == [
        (
            "POST",
            "http://comfy.test:8188/queue",
            {"delete": ["owned-pending"]},
        )
    ]


def test_generate_image_timeout_deletes_only_its_pending_prompt(monkeypatch):
    import asyncio
    import app.services.image_generation as image_generation

    class _Clock:
        def __init__(self):
            self.calls = 0

        def time(self):
            self.calls += 1
            return 0.0 if self.calls == 1 else 20.0

    class _TimeoutClient:
        def __init__(self):
            self.calls = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json):
            self.calls.append(("POST", url, json))
            if url.endswith("/prompt"):
                return _FakeResponse({"prompt_id": "timed-out-owned-prompt"})
            if url.endswith("/queue"):
                return _FakeResponse()
            raise AssertionError(f"unexpected POST URL: {url}")

        async def get(self, url, **kwargs):
            self.calls.append(("GET", url, kwargs))
            if url.endswith("/history/timed-out-owned-prompt"):
                return _FakeResponse({})
            raise AssertionError(f"unexpected GET URL: {url}")

    client = _TimeoutClient()
    clock = _Clock()
    monkeypatch.setattr(image_generation.httpx, "AsyncClient", lambda **kwargs: client)
    monkeypatch.setattr(image_generation.asyncio, "get_running_loop", lambda: clock)
    request = ImageGenerationRequest(
        prompt="A cartoon fox",
        workflow={"10": {"inputs": {"text": "old"}}},
        positive_node_id="10",
        server_url="http://comfy.test:8188",
        timeout_seconds=15,
    )

    with pytest.raises(RuntimeError, match="generation timed out"):
        asyncio.run(image_generation.generate_image(request))

    queue_deletes = [
        call for call in client.calls
        if call[0] == "POST" and call[1].endswith("/queue")
    ]
    assert queue_deletes == [
        (
            "POST",
            "http://comfy.test:8188/queue",
            {"delete": ["timed-out-owned-prompt"]},
        )
    ]
    assert not any(call[1].endswith("/interrupt") for call in client.calls)
