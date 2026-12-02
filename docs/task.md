# Task와 cron

이 안내에서는 Task 클래스를 정의하고 Worker에 등록해 로컬 시간표에 따라 실행하는 방법을 설명합니다. 풀 구성과 직접적인 제출·결과 수신 계약은 [실행 풀 안내](pools.md)를 참고하세요.

English: [Tasks and cron](task.en.md)

## 사전 조건과 첫 Task

Python 3.10 이상과 BeatKeeper 설치가 필요합니다. 다음 내용을 저장소 루트의 `task_example.py`로 저장한 다음 `python task_example.py`로 실행합니다.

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

`*/5`는 매시 0, 5, 10분 등 5분 간격입니다. 실행 직후 현재 분은 재생하지 않으므로 다음에 일치하는 분까지 기다립니다. 실행되면 `Preparing task`, `Running report`, `Task result: done`을 확인할 수 있습니다. `Ctrl+C`는 새 제출을 멈추고 이미 제출한 작업과 정리를 마친 뒤 종료하도록 요청합니다.

## Task와 일정

각 Task는 `Task`를 상속하고 필수 `properties=Properties(...)`로 다섯 일정 필드를 지정하며 `run()`을 구현합니다. 생략된 필드는 `*`이며 모든 값을 뜻합니다.

| 필드 | 범위 | 예시 |
| --- | --- | --- |
| `minute` | 0–59 | `minute="*/5"` |
| `hour` | 0–23 | `hour="9"` |
| `day` | 1–31 | `day="1,15"` |
| `month` | 1–12 또는 월 이름 | `month="JAN,MAR"` |
| `weekday` | 일요일 0/7, 토요일 6 또는 요일 이름 | `weekday="MON-FRI"` |

숫자, 이름, `*`, 쉼표로 나열한 값, 범위와 범위 또는 `*`의 단계 표기를 사용할 수 있습니다. 예를 들어 `Properties(minute="*/15", hour="8-10/2")`는 분 0, 15, 30, 45 중 하나이면서 8시와 10시에 해당합니다. `Month`와 `Weekday`에서 상수·범위를 지정할 수도 있습니다.

```python
from BeatKeeper import Month, Properties, Weekday

Properties(weekday=Weekday(Weekday.MONDAY, Weekday.FRIDAY))
Properties(month=Month(Month.JANUARY, Month.MARCH))
```

일정은 시스템 로컬 시간의 분 경계에서 판단합니다. `day`와 `weekday`가 모두 제한된 경우 두 필드 중 하나가 맞으면 실행하며, 둘 중 한 필드에 `*`가 포함되면 다른 필드와 함께 AND로 판정합니다. 현재 실행 중인 같은 Task의 다음 발생은 중복 실행하지 않고 건너뜁니다. Worker는 시작 전의 발생이나 중단된 기간을 재생하지 않습니다.

## Hook과 생명주기

Task의 `setups`, `completes`, `errors`에는 callback 하나 또는 순서가 있는 callback 시퀀스를 지정합니다. setup은 `run()` 전에, complete는 성공한 결과와 함께 실행됩니다. setup·run·complete가 실패하면 Error hook에 Task 인스턴스와 예외를 전달한 뒤 실패를 전파합니다. hook은 Task를 실행하는 pool 실행 환경에서 호출됩니다.

Worker의 `setups`와 `cleanups`는 `WorkerSetup` 및 `WorkerCleanup` 객체를 받습니다. Setup은 시작 정보 출력 후 일정 감시 전에 Worker를 인자로 받아 호출됩니다. Cleanup은 pool 및 Inspector 정리 뒤 실행됩니다. cleanup이 여러 개면 하나가 실패해도 나머지를 시도합니다.

```mermaid
flowchart TD
  A[Worker 시작 정보 출력] --> B[Worker setup]
  B --> C[일정 감시]
  C --> D{Task 일정 일치}
  D -->|예| E[Pool에 Task 제출]
  E --> F[Task setup]
  F --> G[Task run]
  G --> H{성공}
  H -->|예| I[Task complete hooks]
  H -->|아니오| J[Task error hooks]
  I --> C
  J --> K[실패 전파 및 신규 제출 중단]
  C -->|stop 요청| L[제출 작업과 Pool 정리]
  K --> L
  L --> M[Worker cleanup]
```

일반 종료에서는 `Worker.stop()`이 새 제출을 멈추도록 요청하며 `Worker.run()`이 이미 제출한 작업을 정리한 뒤 반환합니다. 작업 실패는 정리를 거쳐 `run()` 호출자에게 전파됩니다. 별도 스레드에서 `run()`을 실행했다면 그 스레드의 종료는 호출자가 기다려야 합니다.

## 저장소 샘플

저장소 루트에서 `python -m pip install --editable .`을 완료한 뒤 `python samples/sample.py`를 실행하면 실제 `ProcessPool`을 사용하는 예제를 볼 수 있습니다. 여러 cron 일정을 등록하고, `Ctrl+C`로 안전하게 종료합니다. Inspector endpoint는 [Inspector 안내](inspector.md), 실행 풀의 제약은 [실행 풀 안내](pools.md)에 설명되어 있습니다.
