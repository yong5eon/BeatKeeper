# 구현 종합

## 스케줄링 워커

`src/`의 `Cron`이 5필드 일정을 검증하고, `Task` 하위 클래스는 `Properties`로 일정을 선언한다. 월·요일은 `Month`·`Weekday` 상수 또는 범위로 지정할 수 있다. 작업 인스턴스는 실행 환경에서 생성되며 `setups` → `run` → `completes` callback 순서로 실행된다.

`Worker`는 시작 이후 로컬 분 경계에 등록된 Task를 판정하고 Pool의 완료·실패 알림으로 중복 실행과 실행 중 발생 누적을 방지한다. stop 또는 작업 실패 시 제출된 작업을 정리하고 실행기를 종료한다. `Pool`, `ThreadPool`, `ProcessPool`은 `max`와 환경별 `setups`·`cleanups`를 제공한다. `Startup`은 시작 배너, 풀 및 등록된 작업의 일정과 hook을 표시한다.

`samples/sample.py`는 매분부터 매년까지의 일정을 예시하며 ProcessPool main guard를 제공한다. 런타임에 외부 스케줄링 라이브러리나 event broker는 사용하지 않는다.

## 실행 책임과 결과 전달

`Task.execute(task_type)` static method가 실행할 클래스를 명시적으로 받아 새 인스턴스에서 lifecycle을 실행한다. setup·run·complete 실패 시 errors를 선언 순서로 호출하고 예외를 전파한다. handler 자체가 실패하면 이후 handler를 실행하지 않는다.

`Pool.resolve_pool_size`와 `Pool.cb`는 크기 결정과 callback 정규화를 담당한다. `Executor.cleanup`·`Executor.send`·`Executor.execute`는 정리·결과 알림·실행 루프를 소유하며 cleanup 목록은 `self.cleanups`다. 이전 모듈 함수와 Future·collector는 현재 구현이 아니다.

Worker는 `execute_occurrence`를 제출해 완료 시각만 받는다. ProcessPool의 Task 결과는 같은 환경의 complete hook에 전달되며 직렬화할 필요가 없다. 반대로 `pool.submit(Task.execute, TaskType)`의 직접 제출은 결과를 전송하므로 pickle 가능한 반환값이 필요하다.

시작 출력은 사용자가 옮긴 LOGO·색상 helper를 사용한다. 7줄 전체에 대칭적인 색상 강약을 적용하고, 비터미널과 `NO_COLOR`에서는 색상을 사용하지 않는다.

## 기록과 검증

- [초기 구현 기록](implements/1796026983483.md)
- [Pool Future 취소 처리](implements/1796033318225.md)
- [Pool 실패 경로 부분 수정](implements/1796041931001.md)
- [Pool 결과 처리 간소화](implements/1796043588260.md)
- [관련 테스트 결과](tasks/1796043588260.md)
- [인수 검증 후 로컬 리뷰](tasks/1796040656829.md)
- [확정된 실행 책임과 시작 표시](implements/1796051435049.md)
- [현재 인수 검증](checks/1796051753659.md)
- [완료 알림 경계 수정](implements/1796052315352.md)
- [수정 후 인수 검증](checks/1796052340859.md)
- [수정 재검토와 완료 정리](tasks/1796052452743.md)

로컬 리뷰에서 추가 수신된 완료 알림이 분 경계 전에 완료된 Task의 다음 발생을 막는 경로를 재현했다. 사용자 승인에 따라 `completed` 존재 여부 대신 실제 완료 시각도 비교하도록 최소 수정했다. 경계와 같거나 이후에 끝난 작업의 중복 방지는 유지한다.

최신 인수 검증은 Linux/Python 3.15.2에서 영향받은 Worker·두 Pool 통합 테스트 14개 통과와 변경 없는 Task·Pool 11개 및 cron 5개 결과 재사용으로 AC-001~010을 확인했다. 수정 후 재검토에서 미해결 발견사항은 없다. 실제 OS DST 전환, 실제 분 경계의 샘플 CLI 및 인터랙티브 Ctrl+C는 수행하지 않았다.
