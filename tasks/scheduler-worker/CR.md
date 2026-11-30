# BeatKeeper cron 스케줄링 워커 추가

## 변경 내용

표준 라이브러리 기반 5필드 cron과 `Task`·`Properties`·`Worker`를 추가했습니다. ThreadPool과 ProcessPool의 실행 환경별 hook 및 작업별 오류 hook을 지원하고 시작 시 7줄 컬러 로고와 등록된 작업·일정을 표시합니다.

현재 코드와 `samples/sample.py`를 확정 기준으로 문서·요구사항과 검증 기록을 맞췄습니다. `execute_task(TaskType)`은 `Task.execute(TaskType)`으로 변경하며, Pool은 Future 대신 작업 ID와 완료·실패 알림을 제공합니다. 기존 `Run`·`schedule`·메소드 hook 및 `max_workers` 사용법은 각각 `Task`·`Properties`·callback 및 `max`로 변경해야 합니다.

리뷰에서 재현한 일정 누락 1건은 사용자 승인으로 최소 수정했습니다. 완료 알림을 뒤늦게 받아도 실제 완료 시각이 분 경계 전이면 다음 발생을 실행하고, 경계와 같거나 이후이면 기존처럼 건너뜁니다.

ProcessPool의 Task와 hook은 import 및 pickle 가능해야 합니다. Worker는 성공 시 완료 시각만 받으므로 Task 반환값은 직렬화할 필요가 없고, Pool에 직접 제출하는 작업의 반환값은 pickle 가능해야 합니다.

## 변경 유형

- [x] 기능 추가
- [x] 호환성에 영향을 주는 변경
- [x] 문서 또는 예제 변경

## 검증

- [x] 관련 테스트를 실행했습니다.
- [x] 문서와 예제를 확인했습니다.

Linux/Python 3.15.2에서 경계 누락 수정 후 관련 테스트 14개가 통과했습니다. 앞선 인수 검증에서 통과한 영향 없는 Task·Pool 11개와 소스·테스트가 동일한 cron 5개 결과는 재사용했습니다. 인수 기준 AC-001~010의 동적·정적 증거는 `tasks/scheduler-worker/checks/1796052340859.md`와 연결된 원본 로그에 정리했습니다.

실제 OS DST 전환, 실제 분 경계를 기다리는 전체 샘플 CLI와 인터랙티브 Ctrl+C 종료는 실행하지 않았습니다. 샘플 Task 7개는 실제 spawn에서 실행했고, main의 등록·run 호출은 mock 기반 테스트로 확인했습니다. 로컬 리뷰와 승인된 수정의 재검토를 마쳤고 미해결 발견사항은 없습니다.

## 확인 사항

- [x] 변경 범위와 최종 리뷰를 확인했습니다.
- [x] 공개 API 변경과 마이그레이션 방법을 설명했습니다.
- [x] 민감 정보나 불필요한 디버깅 코드를 최종 확인했습니다.
