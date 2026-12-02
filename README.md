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

`ThreadPool` 대신 `ProcessPool`을 사용할 수 있습니다. ProcessPool의 자식은 사용자 setup 전에 SIGINT를 무시하며, 부모의 SIGINT 처리는 변경하지 않습니다. ProcessPool의 Task 클래스와 hook은 import 및 pickle이 가능해야 하며 프로세스 시작 코드를 `if __name__ == "__main__":`로 보호해야 합니다. Worker 경로에서는 Task 반환값이 실행 환경의 Complete hook에 전달되고 Worker에는 완료 시각이나 오류만 전달되므로 반환값을 직렬화할 필요가 없습니다. 반면 `pool.submit(Task.execute, Publish)`로 직접 제출하면 반환값이 프로세스 간 전송되므로 pickle 가능해야 합니다. 이벤트 전송은 사용자 `run()`에서 직접 수행합니다.

## HTTP Inspector

선택적으로 `Inspector`와 `Ping`을 연결하면 Worker 실행 상태를 HTTP로 확인할 수 있습니다. 다음 완성 예제를 `inspector_example.py`로 저장하고, editable 설치한 프로젝트 루트에서 `python inspector_example.py`로 실행합니다.

```python
from signal import (
  SIGINT,
  signal,
)

from BeatKeeper import (
  Inspector,
  Properties,
  Task,
  ThreadPool,
  Worker,
)
from BeatKeeper.Extensions import Ping


class Report(
  Task,
  properties=Properties(),
):
  def run(self) -> None:
    print("매분 실행", flush=True)
    return


def main() -> None:
  worker: Worker = Worker(
    ThreadPool(max=1),
    inspector=Inspector(
      host="127.0.0.1",
      port=9999,
      exts=(Ping(),),
    ),
  )
  worker.register(Report)
  previous = signal(SIGINT, worker.stop)
  try:
    worker.run()
  finally:
    signal(SIGINT, previous)
  return


if __name__ == "__main__":
  main()
```

다른 터미널에서 `curl -i http://127.0.0.1:9999/ping`을 실행하면 실행 중에는 HTTP 200과 `{"status": "ok"}`를 반환합니다. 시작·종료 중이거나 정지한 Worker는 HTTP 503과 `{"status": "unavailable"}`로 판정합니다. 서버가 아직 열리지 않았거나 종료 정리를 마친 뒤에는 연결할 수 없습니다. Ctrl+C로 예제를 종료하며 외부 서비스는 변경하지 않습니다.

- 기본 주소는 `127.0.0.1:9999`입니다. `port=0`이면 운영체제가 빈 포트를 선택하고 실행 중 `inspector.server.server_port`에서 확인할 수 있습니다.
- Ping은 **Worker 실행 상태만** 확인하며 scheduler loop 정체, Task 진행률이나 외부 의존성 장애는 감지하지 않습니다.
- Worker 시작 정보 출력 → Worker setup → Extension `start(inspector)` → HTTP 서버 시작 → 일정 감시 순서입니다. `stop()` 요청 시 즉시 비정상으로 판정하고, 제출된 작업과 Pool 정리 및 Extension `end` 처리가 끝나면 서버를 닫은 뒤 기존 Worker cleanup을 실행합니다.
- 시작·실행 오류가 발생해도 서버와 Pool을 정리합니다. 기존 Worker 실행 오류, Pool 종료 오류, Worker cleanup 오류의 우선순위를 유지하며 Inspector 정리 오류로 기존 오류를 덮어쓰지 않습니다.
- 서버는 표준 라이브러리 `wsgiref`와 요청별 스레드를 사용하는 **진단용 참조 WSGI 서버**이며 production용이 아닙니다. 인증·TLS를 제공하지 않으므로 신뢰할 수 없는 네트워크에 노출하지 마세요. 요청 스레드는 daemon이며 종료 시 오래 실행되는 요청을 기다리지 않습니다.

### Extension 작성

`Extension("/example")`을 상속하고 `__call__(inspector) -> Response`를 구현해 `exts`에 등록합니다. `handle(inspector, environ)`은 기본적으로 `__call__(inspector)`에 위임하며 요청 정보가 필요한 경우 재정의할 수 있습니다. 경로는 `/`로 시작하는 URL 경로여야 하며 UTF-8 URL 인코딩을 적용한 요청과 일치합니다. 인코딩 형태만 다른 같은 경로를 포함해 중복 등록은 금지됩니다. 기본 메소드는 `GET`, `HEAD`이고 미등록 경로는 404, 지원하지 않는 메소드는 405와 `Allow` 헤더를 반환합니다. `HEAD`는 같은 상태·헤더를 반환하되 본문은 보내지 않습니다.

`Response(status="200 OK", body=b"hello", content_type="text/plain; charset=utf-8", headers=())`에서 `body`는 바이트입니다. 추가 응답 헤더도 전달되며 `Content-Type`, 바이트 길이 기준 `Content-Length`, `Cache-Control: no-store`는 Inspector가 설정합니다.

선택적인 hook은 등록 순서대로 부모 Worker에서 실행됩니다.

- `start(inspector) -> None`: HTTP 서버 시작 전 한 번 호출합니다.
- `begin(task: str) -> object`: Pool에 제출하기 직전에 호출하고 확장별 context를 반환합니다. `task`는 `모듈명.qualified_name` 식별자입니다.
- `end(task: str, context: object, success: Optional[bool]) -> None`: 결과 수신 시 호출합니다. 성공은 `True`, 실행 실패는 `False`, 제출 실패나 결과 유실은 `None`입니다. 종료 중 배수된 결과도 처리하며, 반환된 각 context의 `end`는 한 번만 시도합니다. 일부 `begin`이 실패하면 앞서 준비된 context는 `None`으로 정리합니다.

이 경계는 실제 실행 스레드·프로세스에서의 Task 시작·종료 시각과 다를 수 있습니다. hook 실패는 정리 후 호출자에게 전파하지만 원래 실행·제출 오류가 있으면 이를 보존합니다. HTTP 처리는 hook과 동시에 실행될 수 있으므로 확장 공유 상태는 직접 동기화해야 합니다. ProcessPool에는 기존과 동일하게 `Worker.execute(task_type)`만 제출하고 Inspector와 context는 부모에 남습니다.

Inspector를 생략하면 기존 Worker 및 무인자 `Executor.shutdown()` 계약을 그대로 사용합니다. Inspector를 연결하는 사용자 정의 Executor는 `shutdown(observer=...)`를 지원해야 합니다. observer는 종료 중 수신한 `(작업 ID, 성공 여부, 결과 또는 예외)`를 받으며, observer가 실패해도 나머지 결과와 cleanup을 처리해야 합니다.

### Metrics와 Status

`BeatKeeper.Extensions`의 `Metrics`와 `Status`를 Ping과 함께 등록합니다.

```python
from BeatKeeper.Extensions import Metrics, Ping, Status

inspector = Inspector(
  exts=(
    Ping(),
    Metrics(),
    Status(title="BeatKeeper", description="cron 실행 현황"),
  ),
)
```

`Status`는 등록된 Metrics가 정확히 하나여야 하며 없거나 여러 개면 HTTP 서버 시작 전에 구성 오류가 발생합니다. 등록 순서는 무관합니다. 경로는 `Metrics("/metrics")`, `Status("/status")`로 변경할 수 있습니다.

- `curl http://127.0.0.1:9999/metrics`: Prometheus 0.0.4 텍스트.
- 브라우저의 `http://127.0.0.1:9999/status`: 매초 같은 URL의 JSON을 조회하는 상태 화면.
- `curl -H "Accept: application/json" http://127.0.0.1:9999/status`: Metrics snapshot JSON. 정확한 `Accept: application/json` 이외에는 HTML을 반환합니다.

지표는 `beatkeeper_` 접두사를 사용하며 `task` label은 `모듈명.qualified_name`입니다.

| 지표 | 의미 |
| --- | --- |
| `worker_running`, `worker_uptime_seconds` | Inspector가 판정한 Worker 생명주기와 Metrics 초기화 이후 경과 초 |
| `tasks_active`, `task_oldest_active_seconds` | 부모가 결과를 처리하지 않은 제출 수와 가장 오래된 제출의 경과 초 |
| `tasks_total{outcome="success" 또는 "failure"}` | 결과가 확인된 실행의 누적 성공·실패 수 |
| `task_duration_seconds_count`, `task_duration_seconds_sum` | 확인된 실행 수와 관측 시간 합계(summary, quantile 없음) |
| `tasks_window{window_seconds="1" 또는 "60",outcome}` | 완전히 지난 최근 구간의 실제 완료 수 |
| `task_window_duration_seconds_sum`, `task_window_duration_seconds_max` | 같은 구간에 완료된 실행의 관측 시간 합계와 최대값 |

시간은 **부모의 제출 전 begin부터 결과 처리 end까지**이며 Pool 큐 대기, Task setup/run/complete/error hook 및 결과 수신 지연을 포함합니다. Task 본문만의 실행 시간이 아닙니다. `end(..., None)`인 제출 실패·미제출·결과 유실은 활성 상태만 정리하며 완료 건수와 시간 집계에서 제외합니다. 직접 `Task.execute()` 또는 `pool.submit()`으로 실행한 작업은 Worker 관측 hook을 거치지 않으므로 수집하지 않습니다.

snapshot에는 `instance`, monotonic `sampled_at`, `uptime`, `running`, `window_end`, `tasks`가 있습니다. Task에는 `active`, `success`, `failure`, 누적 `duration`, `oldest_active`, `windows`가 있고 각 `"1"`·`"60"` 구간에는 `success`, `failure`, `duration`, `max_duration`이 있습니다. 최근 구간은 `[floor(sampled_at)-구간초, floor(sampled_at))`에 완료된 실행만 포함하므로 현재 초의 완료는 누적값에만 반영됩니다. 시작 직후 구간에는 시작 이후 자료만 있으며, minute 집계는 초당 수의 추정 배수가 아닙니다.

Metrics는 부모에서 잠금으로 수집하고 Status는 Prometheus 서버나 텍스트를 재해석하지 않고 같은 snapshot을 사용합니다. ThreadPool·ProcessPool 모두 같은 의미이며 성공·실패는 기존 Task 생명주기 결과를 따릅니다. 매번 Inspector를 시작하면 instance와 누적값은 초기화되며 영구 이력은 없습니다. HTML 조회 실패 시 마지막 표는 오래된 자료로 표시합니다.

## 실행

프로젝트 루트의 PowerShell에서 editable 설치 후 실행합니다.

```powershell
python -m pip install --editable .
python samples\sample.py
python -m unittest discover -s tests -v
```

패키지 버전은 Git 이력과 버전 태그에서 계산합니다. GitHub Actions는 pull request와 `master` push에서 설치·테스트와 배포 산출물을 검증합니다. `master`의 자동 배포에는 기존 버전 태그, 릴리스 노트와 `pypi` 환경의 `PYPI_API_TOKEN`이 필요하며, 버전 태그가 없으면 배포를 건너뜁니다.

샘플은 매분, 5분마다, 매시간 정각, 매일 오전 9시 30분, 평일 오후 6시, 매월 1일 자정, 매년 1월 1일 자정에 실행하는 Task를 함께 등록합니다. 생략한 `Properties` 필드는 모든 값(`*`)을 뜻하며 각 Task의 설명에서 패턴을 확인할 수 있습니다. 시스템 로컬 시각의 다음 분부터 해당하는 작업을 출력하고 Ctrl+C로 종료합니다. 외부 서비스는 변경하지 않습니다.

샘플 실행 중에는 `http://127.0.0.1:9999/ping`에서 Worker 실행 상태를 확인할 수 있습니다. Ctrl+C를 누르면 부모가 `worker.stop()`으로 종료를 요청하고, 이미 제출된 작업의 결과를 처리한 뒤 작업과 자원을 정리합니다.
같은 샘플은 `/metrics`와 `/status`도 제공합니다.