# BeatKeeper

## Cron 스케줄링 워커

- 분 단위 5필드 cron 일정에 따라 사용자 `Run` 작업을 실행하는 워커를 추가했습니다. 각 `Run` 하위 클래스는 `schedule` class keyword로 일정을 선언하고 `setup()` → `run()` → `complete(result)` lifecycle을 사용할 수 있습니다.
- 작업 실행은 표준 라이브러리 `ThreadPool` 또는 `ProcessPool`을 선택할 수 있습니다. 외부 스케줄링 라이브러리나 event broker는 필요하지 않습니다.
- 일정은 시스템 로컬 시간으로 해석됩니다. 시작 시각 및 워커 중단 중의 발생은 재생하지 않으며, DST에서 존재하지 않는 시각은 건너뛰고 반복 시각은 각각 실행합니다.
- `stop()`은 종료를 요청하고 즉시 반환합니다. `run()`은 새 제출을 멈추고 이미 제출된 작업을 정리한 뒤 반환합니다. ProcessPool 작업은 import 및 pickle이 가능해야 하며 시작 코드는 main guard로 보호해야 합니다.

사용법과 실행 명령은 루트 `README.md`를 참고하세요.
