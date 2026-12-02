# 실행 풀

실행 풀은 제출된 함수를 여러 실행 환경에서 처리하고 결과 알림을 돌려줍니다. 이 안내는 `ThreadPool`과 `ProcessPool`을 직접 사용하는 방법과 Worker가 풀을 종료하는 방식을 설명합니다. 일정 등록과 Task hook은 [Task와 cron](task.md)을 참고하세요.

English: [Execution pools](pools.en.md)

## 시작 조건과 실행 예제

Python 3.10 이상에서 BeatKeeper를 설치합니다. 아래 내용을 저장소 루트의 `pool_example.py`로 저장하고 `python pool_example.py`를 실행하세요.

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

출력은 `Result: 42`입니다. `submit()`은 정수 작업 ID를 반환합니다. `receive(timeout=...)`은 `(작업 ID, 성공 여부, 결과 또는 예외)`를 반환하고, 지정 시간 안에 알림이 없으면 `None`을 반환합니다. 기본 timeout은 `0`으로, 기다리지 않고 확인합니다. 예제의 timeout은 기다리는 상한이며 느린 작업에서는 `None`을 받을 수 있습니다.

## Pool hook과 종료

`Pool`, `ThreadPool`, `ProcessPool`은 선택적으로 `setups`와 `cleanups` callback 하나 또는 시퀀스를 받습니다. 각 callback은 Task마다가 아니라 각 실행 스레드 또는 프로세스에서 한 번 실행되며 인자를 받지 않습니다. setup에 성공한 실행 환경에서만 cleanup이 실행되고, cleanup이 실패하더라도 남은 cleanup callback을 시도합니다. Pool을 한 번도 사용하지 않고 바로 종료하면 실행 환경은 시작되지 않습니다.

`with` 블록은 끝날 때 `shutdown()`을 호출합니다. 직접 사용할 경우에도 `shutdown()`은 제출한 작업과 cleanup이 끝날 때까지 기다립니다. 아직 `receive()`하지 않은 작업 실패나 pool 실행 환경의 오류도 종료 시 호출자에게 전달됩니다. Worker는 제출·수신·종료를 관리하므로 일반적인 일정 실행에서는 직접 풀을 소유할 필요가 없습니다.

## ThreadPool과 ProcessPool

- `ThreadPool(max=...)`은 thread 실행 환경을 사용합니다.
- `ProcessPool(max=...)`은 `spawn` 방식의 자식 process를 사용합니다. 기본 `max=None`은 논리 CPU 수이며, CPU 수를 확인할 수 없으면 1입니다. 양의 정수를 지정하면 실행 환경 수를 제한합니다.
- `ProcessPool`의 자식은 사용자 setup 전에 `SIGINT`를 무시합니다. 부모 프로세스의 `SIGINT` 처리는 바뀌지 않습니다.
- ProcessPool에 제출되는 함수, 인수, Task 클래스, hook과 setup/cleanup 객체는 import 및 pickle이 가능해야 합니다. process 실행 코드는 `if __name__ == "__main__":`으로 보호하세요.
- Worker를 통해 `Task`를 실행하면 Task 결과와 complete hook은 실행 환경에 남고 Worker에는 종료 시각 또는 예외가 전달됩니다. 따라서 Worker 경로에서는 Task 반환값 자체를 pickle할 필요가 없습니다. 반대로 `pool.submit(Task.execute, SomeTask)`처럼 직접 제출하면 반환값이 process 사이를 이동하므로 pickle 가능해야 합니다.

## 저장소 예제

프로젝트 루트에서 `python -m pip install --editable .`을 한 뒤 `python samples/sample.py`를 실행하면 `ProcessPool`을 사용하는 실제 Worker 사례를 확인할 수 있습니다. 예제는 여러 일정을 등록하고 `Ctrl+C`로 종료합니다. 스케줄에 따른 제출은 [Task 안내](task.md), 표본 실행 상태는 [Inspector 안내](inspector.md)와 [Metrics 안내](metrics.md)를 참고하세요.
