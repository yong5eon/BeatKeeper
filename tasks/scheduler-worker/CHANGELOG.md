# BeatKeeper

## Cron 스케줄링 워커

- 분 단위 5필드 cron 일정에 따라 `Task`를 실행합니다. 클래스에서 `Properties(minute, hour, day, month, weekday)`로 일정을 선언하며 생략한 필드는 `*`입니다.
- `Weekday`와 `Month` 상수 또는 범위로 요일과 월을 지정할 수 있습니다. 일요일은 0 또는 7입니다.
- `ThreadPool`과 `ProcessPool`을 선택하고 작업별 `setups`·`completes`, 실행 환경별 `setups`·`cleanups`를 등록할 수 있습니다. `max=None`은 논리 CPU 수를 사용합니다.
- 워커 시작 시 배너와 등록된 작업, 일정 및 hook을 표시합니다. 샘플에는 매분부터 매년까지 여러 일정이 포함되어 있습니다.
- 일정은 시스템 로컬 시간으로 판정합니다. 시작 분과 중단 기간은 재생하지 않으며 같은 Task의 이전 실행이 끝나지 않으면 해당 발생을 건너뜁니다.
- `stop()`은 종료를 요청하고 즉시 반환합니다. `run()`은 제출된 작업을 정리한 뒤 반환합니다. ProcessPool의 작업과 결과는 import 및 pickle이 가능해야 하며 시작 코드는 main guard로 보호해야 합니다.

이전 `Run`·`schedule`·작업 메소드 hook을 사용했다면 `Task`·`Properties`·callback으로, `max_workers`는 `max`로 변경하세요. 자세한 사용법은 루트 `README.md`를 참고하세요.
