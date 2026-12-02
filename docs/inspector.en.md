# Inspector and Ping

`Inspector` is an optional HTTP diagnostic server that runs with a Worker. Register `Extension` objects to add path responses and hooks that observe Task submissions and outcomes in the parent Worker. This is a local diagnostic server, not a production web server. Metrics and Status are covered in [Metrics and Status](metrics.en.md).

한국어: [Inspector와 Ping](inspector.md)

## Prerequisites and check

Install BeatKeeper on Python 3.10 or later. From the repository root, run `python -m pip install --editable .`, then `python samples/sample.py`. The repository sample runs `ProcessPool`, `Inspector`, `Ping`, `Metrics`, and `Status` together. While it is running, use another terminal:

```shell
curl -i http://127.0.0.1:9999/ping
```

While the Worker is running, expect HTTP `200` and `{"status": "ok"}`. While the HTTP server is open, it responds with `503` and `{"status": "unavailable"}` during startup or shutdown and when the Worker is stopped. The endpoint cannot be reached before the server opens or after it closes. The sample also schedules minute-based tasks, but you can check the endpoint before the next task runs. Press `Ctrl+C` in the sample terminal to stop it.

A minimal configuration looks like this:

```python
from BeatKeeper import Inspector, ThreadPool, Worker
from BeatKeeper.Extensions import Ping

worker = Worker(
  ThreadPool(max=1),
  inspector=Inspector(
    host="127.0.0.1",
    port=9999,
    exts=(Ping(),),
  ),
)
```

This snippet illustrates configuration. For a complete runnable scheduled program, use the repository's `samples/sample.py`.

## Extension contract

The public API includes `Extension` and `Response` from `BeatKeeper.Extension`, and `Inspector` from `BeatKeeper.Inspector`. An Extension takes a URL path beginning with `/` and implements `__call__(inspector) -> Response`.

```python
from BeatKeeper import Extension, Response


class Ready(Extension):
  def __init__(self) -> None:
    super().__init__("/ready")

  def __call__(self, inspector) -> Response:
    return Response(body=b"ready\n")
```

`Response` bodies are bytes. The default methods are `GET` and `HEAD`; `HEAD` returns the same status and headers without a body. Duplicate paths are rejected. An unregistered path returns 404; an unsupported method returns 405 with an `Allow` header.

Optional Extension hooks run in the parent Worker:

- `start(inspector)` runs once before the HTTP server is opened.
- `begin(task)` runs just before the Worker submits a Task to its pool and returns an Extension-specific context.
- `end(task, context, success)` runs after an outcome is processed. `success` is `True` on success, `False` on execution failure, and `None` when the result is unknown, such as a submission failure or lost outcome.

Task identifiers use `module.qualified_name`. If a `begin` hook fails, contexts from earlier successful hooks are cleaned up with `end(..., None)`. Outcomes drained during shutdown are also observed, and each context's `end` is attempted only once. These hook boundaries may differ from the actual Task function's start and finish. HTTP requests can run concurrently with hooks, so an Extension must synchronize any shared state itself.

A custom Executor used with Inspector must support `shutdown(observer=...)`. Outcomes received during shutdown are sent through the Worker observer path. Without Inspector, the existing custom Executor contract remains the no-argument `shutdown()`.

## Server limits and shutdown

- The default address is `127.0.0.1:9999`. With `port=0`, the OS chooses a free port; while running, read it from `inspector.server.server_port`.
- The server is a diagnostic reference server based on the standard-library `wsgiref`. It provides neither authentication nor TLS; do not expose it to untrusted networks.
- Requests use daemon threads. The server does not wait for long-running request threads when it shuts down.
- Ping reports only Worker lifecycle state. It is not a heartbeat for a stalled scheduler loop, Task progress, or external dependency health.
- While the HTTP server is open, Ping reports unavailable during startup or shutdown and when the Worker is stopped. The server opens after Extension startup hooks and closes after pool outcomes and Extension Task `end` hooks have been handled. No HTTP response is available before the server opens or after it closes.

Workers can also run without an Inspector. See [Tasks and cron](task.en.md) for Task lifecycle and `Worker.stop()`, and [Execution pools](pools.en.md) for pool shutdown.
