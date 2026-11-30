# 스케줄링 워커 구현

## 이슈 및 작업 정보

- 작업 키: `scheduler-worker`
- 요청 구분: 목표 기반
- 대상 프로젝트: `.`
- 작업 브랜치: `task/scheduler-worker`
- 베이스 브랜치: `master`
- 지식 경로: `stack/`
- 진행 상태: `complete` — 확정 계약 정렬, 승인된 경계 누락 수정·인수 검증·재검토 완료
- 시작 기록: [작업 시작](tasks/1796024747652.md)
- 조사 기록: [사전 조사](tasks/1796025009379.md)
- 조사 판단 근거: [JustStream 및 표준 API 조사](context/1796025009379.md)
- 후속 결정: [스케줄 유형 결정](tasks/1796025508600.md)
- 요구사항: [확정 요구사항](REQUIREMENTS.md)
- 계획: [구현 계획](PLAN.md)
- 최신 구현: [완료 알림 경계 수정](implements/1796052315352.md)
- 구현 실행 기록: [구현 및 관련 검증](tasks/1796026983483.md)
- 최신 작업: [경계 누락 수정 재검토와 완료 정리](tasks/1796052452743.md)
- 최신 판단 근거: [완료 알림과 실제 완료 시각 구분](context/1796052315352.md)
- 완료 기록: [현재 결과의 재검토와 완료 정리](tasks/1796052452743.md)
- 이전 완료 기록: [초기 최종 리뷰 및 완료 정리](tasks/1796027782658.md)
- 이전 인수 검증: [Pool 실패 경로 부분 검증](checks/1796041931001.md) — 이후 코드 변경으로 Pool 관련 판정 무효
- 최신 인수 검증: [완료 알림 경계 수정 후 인수 검증](checks/1796052340859.md)
- 리뷰 수정 검증: [README 계약 수정 확인](checks/1796027686699.md)
- 구현 종합: [IMPLEMENTS.md](IMPLEMENTS.md)
- 작업 종합: [TASKS.md](TASKS.md)
- 변경 로그: [CHANGELOG.md](CHANGELOG.md)
- 변경 적용 요청서: [CR.md](CR.md)
- 계획 판단 근거: [구현 순서와 검증 경계](context/1796026528312.md)

## 작업 요청 원문

`yong5eon/JustStream`을 참고해서 JustStream은 이벤트를 수신하는 워커지만 BeatKeeper는 인터벌을 가지고 이벤트를 발행하거나 작업을 수행, 등록한 스케줄에 따라 이벤트를 발행하거나 작업을 수행하는 스케줄링 워커를 만들어.

여기선 Run 대신 머가 좋을려나 두가지 타입일텐데

통합이 가능하면 Run 으로 해도 되고 인터페이스를 나눠서 할거면

RunInterval
RunSchedule

머 이렇게??

이름은 아마도 내가 마음에 들때까지 바꿀지 모르니 잘 작명 해보고

여기도 마찬가지로 Setup 과 Complete 가 있어야 하고

되도록이면 __init_subclass__ 를 통해서 interval 과 schedule 을 정의 해야 하고

외부라이브러리 가져다가 쓰면 안되고 순수 파이썬만 가지고 만들도록해

JustStream 처럼 ProcessPool, ThreadPool 선택할 수 있게 해야 하고, 작업(Run) 은 규모가 어떻게 될지 모르니까 Pool 을 통해서 진행하는게 맞을꺼야

## 자료

- 구현 참조: [JustStream at `58a20af`](https://github.com/yong5eon/JustStream/tree/58a20af0b38950d71266497aaa4f2e93b274ffa9)
- API 계약: [Python 3.14 `concurrent.futures`](https://docs.python.org/3.14/library/concurrent.futures.html), [`__init_subclass__`](https://docs.python.org/3.14/reference/datamodel.html#object.__init_subclass__)
- cron 참고: [Linux `crontab(5)` 문법과 DST 동작](https://man7.org/linux/man-pages/man5/crontab.5.html)
- 저장소의 외부 코드 복사본은 보관하지 않았다.
- [요구사항](REQUIREMENTS.md)
- [계획](PLAN.md)
