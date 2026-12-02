# Execution pools

An execution pool runs submitted callables in multiple execution environments and reports their outcomes. This guide covers direct use of `ThreadPool` and `ProcessPool`, and how a Worker shuts down its pool. For scheduled Tasks and Task hooks, see [Tasks and cron](task.en.md).

한국어: [실행 풀](pools.md)

## Prerequisites and runnable example

Install BeatKeeper on Python 3.10 or later. Save this as `pool_example.py` in the repository root and run `python pool_example.py`.

```python
from BeatKeeper import ThreadPool


def add(left: int, right: int) -> int:
  return left + right


def main() -> None:
  with ThreadPool(max=2) as pool:
    task_id = pool.submit(add, 20, 22)
    message = pool.receive(timeout=5)
    if message is None:
      raise TimeoutError("No result arrived within five seconds")
    received_id, success, result = message
    if received_id != task_id:
      raise RuntimeError("Received an unexpected task ID")
    if not success:
      raise result
    print(f"Result: {result}")


if __name__ == "__main__":
  main()
```

It prints `Result: 42`. `submit()` returns an integer task ID. `receive(timeout=...)` returns `(task ID, success flag, result or exception)`, or `None` if no notification arrives within the timeout. The default timeout is `0`, which checks without waiting. The example timeout is an upper bound; slower work may return `None`.

## Pool hooks and shutdown

`Pool`, `ThreadPool`, and `ProcessPool` accept an optional `setups` and `cleanups` callback, or an ordered sequence of callbacks. Each runs once in each worker thread or process, not once per Task, and receives no arguments. Cleanup runs only in an execution environment whose setup succeeded. Remaining cleanup callbacks are attempted if one fails. A pool that is shut down without ever being used does not start execution environments.

Exiting the `with` block calls `shutdown()`. When called directly, `shutdown()` also waits for submitted work and cleanup. It propagates unread task failures and pool execution-environment errors to the caller. A Worker normally owns submission, receipt, and shutdown for scheduled work, so direct pool management is not required for the usual scheduling flow.

## ThreadPool and ProcessPool

- `ThreadPool(max=...)` uses threads.
- `ProcessPool(max=...)` uses child processes with the `spawn` start method. The default `max=None` uses the logical CPU count, or 1 if it cannot be determined. Supply a positive integer to set the number of execution environments.
- A ProcessPool child ignores `SIGINT` before user setup runs. The parent's `SIGINT` handling is unchanged.
- Functions, arguments, Task classes, hooks, and setup/cleanup objects submitted to a ProcessPool must be importable and pickleable. Guard process startup code with `if __name__ == "__main__":`.
- When a Worker runs a Task, the Task result and completion hook remain in the execution environment; the Worker receives a completion timestamp or exception. The Task return value therefore does not need to be pickleable on this Worker path. With direct submission such as `pool.submit(Task.execute, SomeTask)`, the return value crosses the process boundary and must be pickleable.

## Repository example

From the project root, run `python -m pip install --editable .`, then `python samples/sample.py` to see a real Worker using `ProcessPool`. It registers several schedules and can be stopped with `Ctrl+C`. See [Tasks and cron](task.en.md) for scheduled submission, [Inspector and Ping](inspector.en.md) for runtime inspection, and [Metrics and Status](metrics.en.md) for measurements.
