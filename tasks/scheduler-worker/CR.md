# BeatKeeper cron 스케줄링 워커 추가

## 변경 내용

표준 라이브러리 기반 5필드 cron과 `Task`·`Properties`·`Worker`를 추가했습니다. ThreadPool과 ProcessPool의 실행 환경별 hook 및 작업별 hook을 지원하고 시작 시 등록된 작업과 일정을 표시합니다. 기존 `Run`·`schedule`·메소드 hook 및 `max_workers` 사용법은 각각 `Task`·`Properties`·callback 및 `max`로 변경해야 합니다.

## 변경 유형

- [x] 기능 추가
- [x] 호환성에 영향을 주는 변경
- [x] 문서 또는 예제 변경

## 검증

- [x] 관련 테스트를 실행했습니다.
- [x] 문서와 예제를 확인했습니다.

Future 제거 후 Pool 테스트 13개, Worker 테스트 12개, Task 테스트 2개가 통과했습니다. 실제 OS DST 전환과 인터랙티브 Ctrl+C 종료는 확인하지 않았습니다.

현재 Pool 변경에 대한 최종 인수 검증과 로컬 리뷰는 남아 있습니다. 기존 Future 기반 Pool 및 일반 Executor 계약은 완료·실패 알림을 사용하는 Pool 계약으로 변경했습니다.

## 확인 사항

- [ ] 변경 범위와 최종 리뷰를 확인했습니다.
- [x] 공개 API 변경과 마이그레이션 방법을 설명했습니다.
- [ ] 민감 정보나 불필요한 디버깅 코드를 최종 확인했습니다.
