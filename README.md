# BeatKeeper

표준 라이브러리만 사용하는 로컬 시간 cron 워커입니다.

## 사용

```python
from BeatKeeper import (
  Properties,
  PoolCleanup,
  PoolSetup,
  Task,
  TaskComplete,
  TaskError,
  TaskSetup,
  ThreadPool,
  Worker,
  WorkerCleanup,
  WorkerSetup,
)

class PublishSetup(TaskSetup):
  def __call__(self, task: Task) -> None:
    print("작업 준비", flush=True)

class PublishComplete(TaskComplete):
  def __call__(self, task: Task, result: object) -> None:
    print(result)

class PublishError(TaskError):
  def __call__(self, task: Task, error: Exception) -> None:
    print("작업 실패:", error)

class Publish(
  Task,
  properties=Properties(
    minute="*/5",
    hour="*",
    day="*",
    month="*",
    weekday="*",
  ),
  setups=PublishSetup(),
  completes=PublishComplete(),
  errors=PublishError(),
):
  def run(self) -> str:
    # 필요한 이벤트 발행 또는 일반 작업을 수행합니다.
    return "완료"

class PoolResourceSetup(PoolSetup):
  def __call__(self) -> None:
    print("실행 환경 준비", flush=True)

class PoolResourceCleanup(PoolCleanup):
  def __call__(self) -> None:
    print("실행 환경 정리", flush=True)

class PrepareWorker(WorkerSetup):
  def __call__(self, worker: Worker) -> None:
    print("워커 준비", len(worker.tasks), flush=True)

class CleanupWorker(WorkerCleanup):
  def __call__(self, worker: Worker) -> None:
    print("워커 정리", flush=True)

worker = Worker(
  ThreadPool(
    max=2,
    setups=PoolResourceSetup(),
    cleanups=PoolResourceCleanup(),
  ),
  setups=PrepareWorker(),
  cleanups=CleanupWorker(),
)
worker.register(Publish)
worker.run()
```

`setups`, `completes`, `errors`는 단일 callback 또는 순서가 있는 callback 시퀀스를 받습니다. Setup은 `run()` 전에, Complete는 성공한 뒤 실행됩니다. Setup·작업·Complete가 실패하면 Error에 Task 인스턴스와 예외를 전달하고 오류를 전파합니다. Error callback이 실패하면 이후 Error callback은 실행되지 않고 그 오류가 전파됩니다.

`Task.execute(Publish)`로 직접 실행할 수도 있습니다. 호출할 때마다 새 Task 인스턴스를 만들고 같은 hook 흐름을 거쳐 `run()`의 결과를 반환합니다.

`Pool`, `ThreadPool`, `ProcessPool`의 `max`는 worker 수입니다. `None`이면 `os.cpu_count()`의 논리 CPU 개수를 사용하고, 개수를 확인할 수 없으면 1을 사용합니다. 기존 `max_workers` 인자는 `max`로 변경해야 합니다.

`Worker.run()`은 시작할 때 BeatKeeper 배너와 실행 Pool, 등록된 Task의 일정 및 hook을 출력합니다. 터미널에서는 배너에 색을 적용하며 `NO_COLOR` 환경 변수로 색을 끌 수 있습니다.

Worker의 `setups`는 시작 정보 출력 뒤, 일정 감시 전에 Worker를 인자로 받아 등록 순서대로 실행됩니다. `cleanups`는 제출된 작업과 실행기가 정리된 뒤 실행되며, 한 cleanup이 실패해도 나머지를 시도합니다. Pool의 `setups`·`cleanups`는 각 실행 스레드·프로세스를 위한 별도 훅이며 인자를 받지 않습니다.

`ThreadPool`과 `ProcessPool`도 `setups`와 `cleanups` callback을 받습니다. 각 callback은 Task마다가 아니라 각 worker 실행 환경에서 한 번 호출됩니다. 실행 환경 setup이 성공한 경우에만 cleanup을 실행하며, cleanup callback 하나가 실패해도 나머지 cleanup을 모두 시도합니다. Pool setup·cleanup 실패는 완료 알림 또는 Pool 종료 시 호출자에게 전달됩니다.

Pool의 `submit()`은 작업 ID를 반환하고, `receive(timeout=0)`은 완료 알림 `(작업 ID, 성공 여부, 결과 또는 예외)`을 반환합니다. 알림이 없으면 `None`을 반환하고, 실행 환경 오류의 작업 ID는 `None`입니다. `shutdown()`은 제출된 작업과 cleanup을 기다리며 아직 받지 않은 오류를 전파합니다. 이전 Future 기반 API 및 일반 `concurrent.futures.Executor`는 지원하지 않습니다.

`Properties`는 `minute`(분), `hour`(시), `day`(월의 날짜), `month`(월), `weekday`(요일) 패턴을 각각 문자열로 받습니다. 생략된 필드는 `*`이며, 패턴은 Task 클래스가 정의될 때 검증됩니다. 기존 `day_of_month`와 `day_of_week`는 각각 `day`와 `weekday`로 변경해야 합니다. `stop()`은 종료를 요청하고 즉시 반환합니다. `run()`은 새 제출을 멈춘 뒤 이미 제출된 작업이 끝날 때까지 기다리고 실행기를 정리합니다. Worker를 별도 스레드에서 실행했다면 해당 스레드의 종료를 별도로 기다려야 합니다. 작업 실패는 제출을 중지하고 작업을 정리한 후 `run()`에서 전파됩니다. 같은 Worker에서 같은 Task는 동시에 실행되지 않으며 실행 중 발생은 건너뜁니다. 시작 분과 중단된 기간은 재생하지 않습니다.

일정은 분, 시, 월의 일, 월, 요일 순서의 5필드 cron입니다. 숫자, 월·요일 이름, `*`, 목록, 범위와 범위 또는 `*`의 단계 표기를 지원합니다. 월의 일과 요일이 모두 제한되면 둘 중 하나가 일치할 때 실행하며, 필드에 `*`가 포함되면 해당 필드는 OR 판정에서 제한되지 않습니다. 시스템 로컬 시간의 DST에서 존재하지 않는 분은 건너뛰고 반복되는 분은 각각 판정합니다. 이전 실행이 계속 중이면 중복 실행 방지에 따라 해당 발생은 건너뜁니다.

요일과 월은 문자열 대신 상수와 범위로 지정할 수 있습니다.

```python
from BeatKeeper import Month, Properties, Weekday

Properties(weekday=Weekday.MONDAY, month=Month.JANUARY)
Properties(weekday=Weekday(Weekday.MONDAY, Weekday.FRIDAY))
Properties(month=Month(Month.JANUARY, Month.MARCH))
Properties(weekday=Weekday(0), month=Month(1, 3))
```

범위는 양 끝을 포함하며 역순 범위는 허용하지 않습니다. 요일은 일요일이 `0` 또는 `7`, 월요일이 `1`이고, 월은 1월이 `1`입니다. 문자열 패턴도 그대로 사용할 수 있습니다.

`ThreadPool` 대신 `ProcessPool`을 사용할 수 있습니다. ProcessPool의 Task 클래스와 hook은 import 및 pickle이 가능해야 하며 프로세스 시작 코드를 `if __name__ == "__main__":`로 보호해야 합니다. Worker 경로에서는 Task 반환값이 실행 환경의 Complete hook에 전달되고 Worker에는 완료 시각이나 오류만 전달되므로 반환값을 직렬화할 필요가 없습니다. 반면 `pool.submit(Task.execute, Publish)`로 직접 제출하면 반환값이 프로세스 간 전송되므로 pickle 가능해야 합니다. 이벤트 전송은 사용자 `run()`에서 직접 수행합니다.

## 실행

프로젝트 루트의 PowerShell에서 editable 설치 후 실행합니다.

```powershell
python -m pip install --editable .
python samples\sample.py
python -m unittest discover -s tests -v
```

패키지 버전은 Git 이력과 버전 태그에서 계산합니다. GitHub Actions는 pull request와 `master` push에서 설치·테스트와 배포 산출물을 검증합니다. `master`의 자동 배포에는 기존 버전 태그, 릴리스 노트와 `pypi` 환경의 `PYPI_API_TOKEN`이 필요하며, 버전 태그가 없으면 배포를 건너뜁니다.

샘플은 매분, 5분마다, 매시간 정각, 매일 오전 9시 30분, 평일 오후 6시, 매월 1일 자정, 매년 1월 1일 자정에 실행하는 Task를 함께 등록합니다. 생략한 `Properties` 필드는 모든 값(`*`)을 뜻하며 각 Task의 설명에서 패턴을 확인할 수 있습니다. 시스템 로컬 시각의 다음 분부터 해당하는 작업을 출력하고 Ctrl+C로 종료합니다. 외부 서비스는 변경하지 않습니다.