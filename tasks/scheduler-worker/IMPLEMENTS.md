# 구현 종합

## 스케줄링 워커

`src/`의 `Cron`이 5필드 일정을 검증하고, `Task` 하위 클래스는 `Properties`로 일정을 선언한다. 월·요일은 `Month`·`Weekday` 상수 또는 범위로 지정할 수 있다. 작업 인스턴스는 실행 환경에서 생성되며 `setups` → `run` → `completes` callback 순서로 실행된다.

`Worker`는 시작 이후 로컬 분 경계에 등록된 Task를 판정하고 Pool의 완료·실패 알림으로 중복 실행과 실행 중 발생 누적을 방지한다. stop 또는 작업 실패 시 제출된 작업을 정리하고 실행기를 종료한다. `Pool`, `ThreadPool`, `ProcessPool`은 `max`와 환경별 `setups`·`cleanups`를 제공한다. `Startup`은 시작 배너, 풀 및 등록된 작업의 일정과 hook을 표시한다.

`samples/sample.py`는 매분부터 매년까지의 일정을 예시하며 ProcessPool main guard를 제공한다. 런타임에 외부 스케줄링 라이브러리나 event broker는 사용하지 않는다.

## 기록과 검증

- [초기 구현 기록](implements/1796026983483.md)
- [Pool Future 취소 처리](implements/1796033318225.md)
- [Pool 실패 경로 부분 수정](implements/1796041931001.md)
- [Pool 결과 처리 간소화](implements/1796043588260.md)
- [관련 테스트 결과](tasks/1796043588260.md)
- [인수 검증 후 로컬 리뷰](tasks/1796040656829.md)

Future 제거 후 Pool 테스트 13개, Worker 테스트 12개, Task 테스트 2개가 통과했다. 현재 변경의 전체 인수 검증과 리뷰, 실제 OS DST 전환과 인터랙티브 Ctrl+C는 수행하지 않았다.
