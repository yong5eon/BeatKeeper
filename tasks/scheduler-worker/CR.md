# BeatKeeper cron 스케줄링 워커 추가

## 변경 내용

표준 라이브러리 기반 5필드 cron parser와 `Run`/`Worker` API를 추가했습니다. Run 하위 클래스가 `__init_subclass__(schedule=...)`로 일정을 선언하고 `setup()` → `run()` → `complete(result)`로 실행됩니다. Worker는 ThreadPool 또는 ProcessPool을 사용하며 stop·failure 시 제출 작업을 정리합니다. 사용 예와 실행법은 루트 README 및 `samples/ScheduledRun.py`에 있습니다.

## 변경 유형

- [ ] 버그 수정 및 일반 변경, 핫픽스 처리
- [x] 기능 추가
- [ ] 호환성에 영향을 주는 변경
- [x] 문서 또는 예제 변경
- [ ] 기타

## 검증

- [x] 관련 테스트를 실행했습니다.
- [x] 문서와 예제를 확인했습니다.

검증은 Windows/Python 3.14.5에서 수행했습니다. 전체 unittest 16개, ProcessPool 통합, `py_compile`, whitespace 검사와 `git diff --check`가 통과했습니다. 실제 CLI 샘플에서 작업/결과 출력도 관찰했습니다. Windows subprocess harness로 Ctrl+C 종료 확인은 제한되었으며, Worker stop/drain은 테스트했습니다.

## 확인 사항

- [x] 변경 범위가 요청 사항에 한정되어 있습니다.
- [x] 공개 API나 기존 동작에 영향을 주는 경우 변경 내용과 마이그레이션 방법을 설명했습니다.
- [x] 민감 정보나 불필요한 디버깅 코드를 포함하지 않았습니다.
