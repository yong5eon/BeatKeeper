# BeatKeeper

BeatKeeper runs Python tasks on the machine's local time using cron schedules. It provides task scheduling, thread or process pools, and optional HTTP inspection.

## Key features

- Register tasks with minute-based cron schedules.
- Run tasks in a `ThreadPool` or `ProcessPool`.
- Provide Task setup, completion, and error hooks, plus setup and cleanup hooks for Workers and pools.
- Optionally attach `Inspector` with Ping, Metrics, and Status extensions.

## Installation

Python 3.10 or later is required.

```shell
python -m pip install BeatKeeper
```

## Quick start

```python
from BeatKeeper import Properties, Task, ThreadPool, Worker


class SayHello(Task, properties=Properties(minute="*")):
  def run(self) -> None:
    print("Hello from BeatKeeper", flush=True)


if __name__ == "__main__":
  worker = Worker(ThreadPool(max=1))
  worker.register(SayHello)
  worker.run()
```

Save the code as `hello.py` in the repository root and run `python hello.py` to print a message from the next minute boundary and then every minute. Press `Ctrl+C` to stop.

## Documentation and project information

- Languages: [한국어](README.md) · [Setup guide](README.setup.md)
- [Detailed guides (English)](docs/README.en.md): tasks and cron, pools, Inspector, Metrics, and Status
- [Releases and changelog](https://github.com/yong5eon/BeatKeeper/releases)
- [Source code](https://github.com/yong5eon/BeatKeeper) · [Issues and support](https://github.com/yong5eon/BeatKeeper/issues)
