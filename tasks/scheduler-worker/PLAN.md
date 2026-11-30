# 스케줄링 워커 구현 계획

## 결정된 방향

하나의 `Run`이 실행할 작업과 `setup`·`complete` 생명주기를 소유하고, 클래스 정의 시 `schedule` 키워드로 cron 일정을 선언한다. interval 실행은 사용자가 제외했다. 워커는 `Worker`로 부르고 `ThreadPool`·`ProcessPool`은 Python 표준 라이브러리 `ThreadPoolExecutor`·`ProcessPoolExecutor`를 공개 명칭으로 전달하는 것으로 시작한다. 이 방향은 JustStream의 하나의 `Run` 계약과 자연스럽게 이어지며 별도 인터페이스 중복을 만들지 않는다.

## 변경 구성

| 대상 | 책임 | 관련 기준 |
|---|---|---|
| `src/BeatKeeper/Cron.py` | cron 필드 파싱·검증, 이름과 범위 정규화, 일치 판정. 날짜/요일 규칙을 한 곳에서 소유한다. | AC-001, AC-002 |
| `src/BeatKeeper/Run.py` | abstract `Run`, `__init_subclass__(schedule=...)`, 실행별 `setup()` → `run()` → `complete(result)` 및 실행 풀에서 호출할 모듈 최상위 함수. | AC-001, AC-005 |
| `src/BeatKeeper/Worker.py` | `Run` 등록, 로컬 분 경계 감시, 제출된 Future 상태와 stop 상태, 실행기 소유·종료. 같은 등록 Run의 동시 실행을 막는다. | AC-003~AC-006 |
| `src/BeatKeeper/__init__.py` | `Run`, `Worker`, `ThreadPool`, `ProcessPool` 공개 내보내기. | AC-006, AC-007 |
| `tests/test_cron.py` | 문법 검증·필드 경계·이름·요일·DOM/DOW 조합의 결정적 단위 테스트. | AC-001, AC-002 |
| `tests/test_run.py` | 클래스 생성 검증, cooperative `__init_subclass__`, 실행·hook 순서와 예외 전파. | AC-001, AC-005 |
| `tests/test_worker.py` | 가짜 시계/실행기로 분 스케줄, missed slot, 중복 방지, 등록, stop/drain/failure를 확인. | AC-003~AC-005 |
| `tests/test_pools.py` | 작은 top-level Run을 실제 ThreadPool·ProcessPool에서 제출·완료하고 종료한다. | AC-006 |
| `samples/ScheduledRun.py`, `README.md` | 공개 API와 cron 등록, 두 pool 선택, 실제 CLI 실행 및 ProcessPool main guard를 안내한다. | AC-006, AC-007 |

기존 앱 구조·테스트·패키징 설정은 없으므로 `src/BeatKeeper/`와 `tests/`를 새로 추가한다. 신규 build/lint 의존성은 추가하지 않는다. 테스트는 프로젝트 루트에서 `$env:PYTHONPATH='src'; python -m unittest discover -s tests -v`로 실행한다. 샘플은 `PYTHONPATH=src` 환경에서 `python samples/ScheduledRun.py`로 실행한다.

## 실행 순서와 의존성

1. **완료 — Cron 규칙 파서**: 정해진 필드 범위, 이름, `*`/목록/범위/단계 표기와 DOM/DOW wildcard 판정을 구현하고 parser 경계 테스트를 통과했다. AC-001·AC-002.
2. **완료 — Run 계약**: schedule 문자열을 클래스 생성 시 검증하고 superclass keyword를 보존한다. 실행 단계는 제출된 executor 안에서 순서대로 호출되며 lifecycle 테스트를 통과했다. AC-001·AC-005.
3. **완료 — Worker**: executor 주입, 등록, 시작 epoch minute 이후 로컬 cron 판정, Run당 단일 Future, stop·failure 시 drain·shutdown을 구현하고 fake clock/executor 테스트를 통과했다. AC-003~AC-006.
4. **완료 — Executor 통합·샘플**: 표준 ThreadPool/ProcessPool 및 top-level Run/main guard 샘플을 추가하고 실제 두 pool 테스트를 통과했다. AC-006·AC-007.
5. **완료 — 최종 검증**: AC-001~AC-007 케이스와 실행 증거를 [최종 검증 기록](checks/1796027447846.md)에 남겼다. 전체 unittest 16개, py_compile, whitespace 검사 및 diff check가 통과했다.

구현 및 관련 테스트 결과는 [구현 종합](IMPLEMENTS.md)과 [작업 종합](TASKS.md)에 기록했다.

최종 리뷰에서 확인된 README의 `stop()` 대기 설명을 실제 반환 계약에 맞게 수정했다. 제품 코드·테스트는 변경하지 않았고 `git diff --check`가 통과했으며, [수정 후 문서 검증](checks/1796027686699.md)과 Reviewer 재확인으로 발견사항이 해결됐다. 완료 자료는 [최종 리뷰 및 완료 정리](tasks/1796027782658.md)에 연결했다.

## 검증 계획

| 기준 | 검증 방법 |
|---|---|
| AC-001 | 유효/오류 cron 선언과 class creation exception, 부모 `__init_subclass__`에 미소비 keyword 전달을 `test_cron.py`·`test_run.py`에서 확인 |
| AC-002 | 각 필드의 wildcard/list/range/step/name, Sunday 0·7, 제한된 DOM/DOW OR 및 wildcard-with-step 경계를 직접 대조 |
| AC-003 | 주입 가능한 clock으로 시작한 분은 제외되고 다음 일치 분만 제출되며, DST gap/fold에 해당하는 로컬 wall time 시퀀스에서 누락/반복을 관찰 |
| AC-004 | 실행 중인 Run은 재제출되지 않고, 다른 Run은 같은 pool에서 동시에 진행 가능하며, missed schedule은 queue되지 않음을 가짜 executor로 확인 |
| AC-005 | hook 순서·결과 전달·setup/run/complete 각 실패 위치에서 후속 단계 생략과 예외 전달을 확인 |
| AC-006 | 표준 ThreadPool/ProcessPool에서 실제 future 결과와 정상 shutdown을 확인; ProcessPool 테스트 대상과 함수는 import 가능한 모듈 최상위로 정의 |
| AC-007 | 샘플 실행과 테스트가 외부 패키지 없이 동작하고 README의 명령·예상 로그와 일치하는지 확인 |

1~2단계의 관련 테스트가 통과하면 Worker 통합으로 진행한다. 전체 테스트는 새 프로젝트에 기존 회귀 범위가 없으므로 `unittest discover`가 최종 최소 검증이며, 실패나 회귀 근거 없이는 추가 범위로 넓히지 않는다.

## 위험과 제한

- 시스템 로컬 DST 전환을 테스트하는 OS API 차이를 줄이기 위해 cron 매칭과 worker tick에 시계를 주입하고 wall-clock 시퀀스를 구성한다. 실제 ProcessPool은 현재 Windows 환경에서 spawn 경로를 확인한다.
- ProcessPool의 작업 클래스·실행 helper·반환 결과는 import/pickle 제약을 받는다. 샘플과 테스트는 최상위 정의를 쓰며, README에 사용자 작업의 제약을 안내한다.
- 이벤트 전송 대상이 없으므로 Worker는 broker/API를 추가하지 않는다. 사용자 작업은 `Run.run()` 내부에서 이벤트를 발행한다.
- 동시 실행 제한은 단일 Worker 인스턴스 안에서만 보장한다. 다중 프로세스/호스트에 걸친 분산 잠금과 지속성은 제공하지 않는다.
