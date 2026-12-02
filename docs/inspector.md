# Inspector와 Ping

`Inspector`는 Worker와 함께 실행되는 선택적 HTTP 진단 서버입니다. `Extension`을 등록해 경로별 응답과 Worker가 관찰하는 Task 제출·결과 hook을 추가할 수 있습니다. 이 서버는 로컬 진단용이며 production용 웹 서버가 아닙니다. Metrics와 Status는 [Metrics 안내](metrics.md)에서 다룹니다.

English: [Inspector and Ping](inspector.en.md)

## 실행 조건 및 확인

Python 3.10 이상과 설치된 BeatKeeper가 필요합니다. 저장소 루트에서 `python -m pip install --editable .` 후 `python samples/sample.py`를 실행하면 실제 `ProcessPool`, `Inspector`, `Ping`, `Metrics`, `Status`가 함께 실행됩니다. 샘플이 떠 있는 동안 다른 터미널에서 다음을 실행하세요.

```shell
curl -i http://127.0.0.1:9999/ping
```

Worker가 실행 중이면 HTTP `200`과 `{"status": "ok"}`를 확인합니다. HTTP 서버가 열려 있는 상태에서 시작·종료 중이거나 Worker가 정지한 경우에는 `503`과 `{"status": "unavailable"}`를 반환합니다. 서버가 아직 열리지 않았거나 이미 닫힌 뒤에는 endpoint에 연결할 수 없습니다. 샘플은 분 단위 일정도 실행하므로 다음 Task 발생 전이라도 endpoint 응답을 확인할 수 있습니다. 종료하려면 샘플 터미널에서 `Ctrl+C`를 누릅니다.

간단한 설정 형태는 다음과 같습니다.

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

위 조각은 설정을 보여주는 예시입니다. 실행 가능한 전체 스케줄링 프로그램은 저장소의 `samples/sample.py`를 사용하세요.

## Extension 계약

공개 API는 `BeatKeeper.Extension`의 `Extension`, `Response`와 `BeatKeeper.Inspector`의 `Inspector`입니다. Extension은 `/`로 시작하는 URL 경로를 받고 `__call__(inspector) -> Response`를 구현합니다.

```python
from BeatKeeper import Extension, Response


class Ready(Extension):
  def __init__(self) -> None:
    super().__init__("/ready")

  def __call__(self, inspector) -> Response:
    return Response(body=b"ready\n")
```

`Response`의 본문은 bytes이며 기본 메소드는 `GET`, `HEAD`입니다. `HEAD`는 같은 상태와 헤더를 보내고 본문은 생략합니다. 중복 경로는 허용되지 않고, 등록되지 않은 경로는 404, 지원하지 않는 메소드는 405와 `Allow` 헤더를 반환합니다.

Extension의 선택 hook은 Inspector를 만든 부모 Worker에서 호출됩니다.

- `start(inspector)`: HTTP 서버를 열기 전에 한 번 호출합니다.
- `begin(task)`: Worker가 Task를 pool에 제출하기 직전에 실행하며 Extension별 context를 반환합니다.
- `end(task, context, success)`: 결과 처리 후 호출합니다. `success`는 성공 시 `True`, 실행 실패 시 `False`, 제출 실패나 결과 유실처럼 결과를 알 수 없을 때 `None`입니다.

Task 식별자는 `모듈명.qualified_name`입니다. 일부 `begin` hook이 실패하면 앞서 성공한 context는 `end(..., None)`으로 정리합니다. 종료 중 배수된 결과도 관찰되며 각 context의 `end`는 한 번만 시도합니다. 이 hook은 Task 함수 내부의 시작·종료 시각과 같지 않을 수 있습니다. HTTP 요청은 hook과 동시에 처리될 수 있으므로 공유 상태의 동기화는 Extension이 담당해야 합니다.

Inspector를 사용하는 사용자 정의 Executor는 `shutdown(observer=...)` 계약을 지원해야 합니다. 종료 중 수신한 결과 알림을 Worker 관찰 경로로 보내며, Inspector를 사용하지 않는 기존 사용자 정의 Executor에는 무인자 `shutdown()` 계약이 유지됩니다.

## 서버의 한계와 종료

- 기본 주소는 `127.0.0.1:9999`입니다. `port=0`은 빈 포트를 선택하고 실행 중 `inspector.server.server_port`에서 실제 포트를 확인할 수 있습니다.
- 서버는 표준 라이브러리 `wsgiref` 기반 진단용 참조 서버입니다. 인증과 TLS를 제공하지 않으므로 신뢰할 수 없는 네트워크에 노출하지 마세요.
- 요청은 daemon thread에서 처리되며 서버 종료 시 오래 실행 중인 요청을 기다리지 않습니다.
- Ping은 Worker 생명주기 상태만 확인합니다. scheduler loop의 정체, Task 진행률 또는 외부 의존성 장애를 확인하는 heartbeat가 아닙니다.
- HTTP 서버가 열려 있는 동안 시작·종료 과정이나 정지 상태를 Ping의 unavailable 응답으로 알립니다. 시작 hook 뒤에 서버가 열리며, 종료 시 pool 결과와 Extension의 Task `end` hook 처리를 마친 다음 닫힙니다. 서버가 열리기 전이나 닫힌 뒤에는 HTTP 응답을 받을 수 없습니다.

`Inspector` 없이 Worker를 실행할 수도 있습니다. Task lifecycle과 `Worker.stop()`의 역할은 [Task와 cron](task.md), pool 종료는 [실행 풀](pools.md)을 참고하세요.
