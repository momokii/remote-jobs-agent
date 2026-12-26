"""Scaffold tests; V0 behavior tests are added with each task."""

from remote_jobs_agent import __version__
from remote_jobs_agent.cli import build_parser, main


def test_package_version() -> None:
    assert __version__ == "0.1.0"


def test_parser_shape() -> None:
    parser = build_parser()
    assert parser.prog == "remote-jobs-agent"


def test_main_runs(capsys) -> None:
    assert main([]) == 0
    assert "Dry-run remote job" in capsys.readouterr().out


def test_body_size_limit_middleware_handles_chunked_and_missing_length() -> None:
    import asyncio

    from remote_jobs_agent.web.headers import BodySizeLimitMiddleware

    async def run(chunks: list[bytes], limit: int = 10):
        sent: list[dict] = []
        incoming = list(chunks)

        async def receive():
            if incoming:
                return {
                    "type": "http.request",
                    "body": incoming.pop(0),
                    "more_body": bool(incoming),
                }
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)

        async def app(scope, receive, send):
            received = 0
            while True:
                message = await receive()
                if message.get("type") != "http.request":
                    break
                received += len(message.get("body", b""))
                if not message.get("more_body", False):
                    break
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": str(received).encode()})

        middleware = BodySizeLimitMiddleware(app, max_bytes=limit)
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/x",
            "headers": [],
        }
        await middleware(scope, receive, send)
        return sent

    ok = asyncio.run(run([b"12345", b"67890"]))
    assert ok[0]["status"] == 200
    assert ok[1]["body"] == b"10"
    rejected = asyncio.run(run([b"12345", b"678901"]))
    assert rejected[0]["status"] == 413
    assert rejected[1]["body"] == b"Request too large"
    # DELETE bodies are covered too.
    async def run_delete():
        sent: list[dict] = []

        async def receive():
            return {"type": "http.request", "body": b"12345678901", "more_body": False}

        async def send(message):
            sent.append(message)

        async def app(scope, receive, send):
            raise AssertionError("oversized DELETE must not reach app")

        middleware = BodySizeLimitMiddleware(app, max_bytes=10)
        await middleware(
            {"type": "http", "method": "DELETE", "path": "/x", "headers": []},
            receive,
            send,
        )
        return sent

    delete_sent = asyncio.run(run_delete())
    assert delete_sent[0]["status"] == 413
