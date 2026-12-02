# BeatKeeper

BeatKeeper는 시스템 로컬 시각에 맞춰 Python 작업을 실행하는 cron 워커입니다. Task 일정, Thread/Process 실행 풀, 선택적 HTTP 진단 기능을 제공합니다.

## 주요 기능

- 분 단위 cron 일정으로 Task를 등록하고 실행합니다.
- `ThreadPool` 또는 `ProcessPool`에서 작업을 실행합니다.
- Task의 준비·완료·오류 hook과 Worker 및 pool의 준비·정리 hook을 사용할 수 있습니다.
- 선택적으로 `Inspector`와 Ping, Metrics, Status 확장을 연결할 수 있습니다.

## 설치

Python 3.10 이상이 필요합니다.

```shell
python -m pip install BeatKeeper
```

## 빠른 시작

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

저장소 루트에서 코드를 `hello.py`로 저장하고 `python hello.py`로 실행하면 다음 분 경계부터 매분 메시지를 출력합니다. `Ctrl+C`로 중지할 수 있습니다.

## 문서와 프로젝트 정보

- 언어: [English](README.en.md) · [설정 안내](README.setup.md)
- [상세 매뉴얼 (한국어)](docs/README.md): Task·cron, 실행 풀, Inspector, Metrics와 Status 안내
- [릴리즈와 변경 이력](https://github.com/yong5eon/BeatKeeper/releases)
- [소스 코드](https://github.com/yong5eon/BeatKeeper) · [이슈와 문의](https://github.com/yong5eon/BeatKeeper/issues)
