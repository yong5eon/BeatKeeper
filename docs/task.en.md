# Tasks and cron

This guide shows how to define a Task and register it with a Worker for local-time scheduling. For pool setup and the direct submission/result-receipt contract, see [Execution pools](pools.en.md).

한국어: [Task와 cron](task.md)

## Prerequisites and first task

Install BeatKeeper on Python 3.10 or later. Save the following as `task_example.py` in the repository root and run `python task_example.py`.

```python
from signal import SIGINT, signal

from BeatKeeper import (
  Properties,
  Task,
  TaskComplete,
  TaskError,
  TaskSetup,
  ThreadPool,
  Worker,
  WorkerCleanup,
  WorkerSetup,
)


class PrepareReport(TaskSetup):
  def __call__(self, task: Task) -> None:
    print("Preparing task", flush=True)


class ReportComplete(TaskComplete):
  def __call__(self, task: Task, result: object) -> None:
    print(f"Task result: {result}", flush=True)


class ReportError(TaskError):
  def __call__(self, task: Task, error: Exception) -> None:
    print(f"Task failed: {error}", flush=True)


class FiveMinuteReport(
  Task,
  properties=Properties(minute="*/5"),
  setups=PrepareReport(),
  completes=ReportComplete(),
  errors=ReportError(),
):
  def run(self) -> str:
    print("Running report", flush=True)
    return "done"


class PrepareWorker(WorkerSetup):
  def __call__(self, worker: Worker) -> None:
    print(f"Registered tasks: {len(worker.tasks)}", flush=True)


class CleanupWorker(WorkerCleanup):
  def __call__(self, worker: Worker) -> None:
    print("Worker resources cleaned up", flush=True)


def main() -> None:
  worker = Worker(
    ThreadPool(max=1),
    setups=PrepareWorker(),
    cleanups=CleanupWorker(),
  )
  worker.register(FiveMinuteReport)
  previous = signal(SIGINT, worker.stop)
  try:
    worker.run()
  finally:
    signal(SIGINT, previous)


if __name__ == "__main__":
  main()
```

`*/5` means every five minutes, at minute 0, 5, 10, and so on. The Worker does not replay the current minute, so it waits for the next matching minute. On a run, expect `Preparing task`, `Running report`, and `Task result: done`. `Ctrl+C` requests that new submissions stop and that submitted work and cleanup finish.

## Tasks and schedules

Subclass `Task`, provide the required `properties=Properties(...)`, and implement `run()`. Omitted schedule fields default to `*`, meaning every value.

| Field | Range | Example |
| --- | --- | --- |
| `minute` | 0–59 | `minute="*/5"` |
| `hour` | 0–23 | `hour="9"` |
| `day` | 1–31 | `day="1,15"` |
| `month` | 1–12 or month names | `month="JAN,MAR"` |
| `weekday` | Sunday 0/7 through Saturday 6, or weekday names | `weekday="MON-FRI"` |

Supported forms are numbers, names, `*`, comma-separated values, ranges, and steps on a range or `*`. For example, `Properties(minute="*/15", hour="8-10/2")` matches minutes 0, 15, 30, and 45 during hours 8 and 10. `Month` and `Weekday` also provide constants and range constructors.

```python
from BeatKeeper import Month, Properties, Weekday

Properties(weekday=Weekday(Weekday.MONDAY, Weekday.FRIDAY))
Properties(month=Month(Month.JANUARY, Month.MARCH))
```

Schedules are checked at minute boundaries in system local time. If both `day` and `weekday` are restricted, either one may match; if either includes `*`, the fields are combined with AND. A new occurrence is skipped while the same Task is still running. A Worker does not replay occurrences from before startup or during downtime.

## Hooks and lifecycle

Task `setups`, `completes`, and `errors` accept one callback or an ordered sequence. Setup runs before `run()`; completion hooks receive the successful result. If setup, `run()`, or a completion hook fails, error hooks receive the Task instance and exception, then the failure propagates. These hooks run in the pool execution environment.

Worker `setups` and `cleanups` accept `WorkerSetup` and `WorkerCleanup` callbacks. Setups receive the Worker after startup information is printed and before schedule monitoring begins. Cleanups run after pool and Inspector cleanup. If multiple cleanup hooks are registered, the remaining hooks are attempted even if one fails.

```mermaid
flowchart TD
  A[Print Worker startup information] --> B[Worker setup]
  B --> C[Monitor schedules]
  C --> D{Task schedule matches}
  D -->|Yes| E[Submit Task to pool]
  E --> F[Task setup]
  F --> G[Task run]
  G --> H{Success}
  H -->|Yes| I[Task completion hooks]
  H -->|No| J[Task error hooks]
  I --> C
  J --> K[Propagate failure and stop submissions]
  C -->|Stop requested| L[Drain submitted work and shut down pool]
  K --> L
  L --> M[Worker cleanup]
```

On normal shutdown, `Worker.stop()` requests that new submissions stop; `Worker.run()` cleans up submitted work before returning. A task failure propagates to the `run()` caller after cleanup. If `run()` executes in another thread, the caller must separately wait for that thread to finish.

## Repository sample

From the repository root, install with `python -m pip install --editable .`, then run `python samples/sample.py`. It demonstrates multiple cron schedules with a real `ProcessPool` and supports graceful shutdown with `Ctrl+C`. Its Inspector endpoints are covered in [Inspector and Ping](inspector.en.md); pool constraints are covered in [Execution pools](pools.en.md).
