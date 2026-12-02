# Metrics와 Status

`Metrics`는 Inspector에 연결된 Worker가 제출한 Task의 결과를 부모 프로세스에서 관측하고 Prometheus 텍스트 endpoint를 제공합니다. `Status`는 같은 자료를 JSON API와 HTML 화면으로 보여줍니다. Inspector 설정은 [Inspector와 Ping](inspector.md)을 참고하세요.

English: [Metrics and Status](metrics.en.md)

## 사전 조건과 실행

Python 3.10 이상과 BeatKeeper 설치가 필요합니다. 프로젝트 루트에서 `python -m pip install --editable .`을 한 뒤 `python samples/sample.py`를 실행하세요. 샘플은 `ProcessPool`과 `Inspector`에 `Ping`, `Metrics`, `Status`를 등록합니다. 다른 터미널에서 다음 주소를 확인할 수 있습니다.

```shell
curl http://127.0.0.1:9999/metrics
curl -H "Accept: application/json" http://127.0.0.1:9999/status
```

첫 요청은 `beatkeeper_` 접두사의 Prometheus 0.0.4 텍스트를 출력합니다. 두 번째 요청은 Metrics snapshot JSON을 반환합니다. 브라우저에서 `http://127.0.0.1:9999/status`를 열면 매초 갱신되는 Status 화면을 볼 수 있습니다. 모든 endpoint는 샘플이 실행 중인 동안에만 접근할 수 있습니다.

기본 경로는 `/metrics`와 `/status`입니다. 각각 `Metrics("/measure")`, `Status("/view")`처럼 변경할 수 있습니다. `Status`는 Inspector에 등록된 `Metrics`가 정확히 하나여야 하며, 없거나 둘 이상이면 HTTP 서버를 열기 전에 시작 오류가 발생합니다. 등록 순서는 중요하지 않습니다.

## 관측 범위와 지표

Metrics는 Worker가 제출하기 직전부터 부모가 결과를 처리할 때까지 시간을 측정합니다. 이 값에는 pool 대기, Task setup/run/complete/error hook과 결과 수신 지연이 포함되므로 Task 본문만의 실행 시간이 아닙니다. 성공 또는 실패로 결과가 확인된 실행만 누적 결과와 시간에 포함됩니다.

주요 metric은 다음과 같습니다.

| 이름 | 의미 |
| --- | --- |
| `beatkeeper_worker_running` | Inspector가 판단하는 Worker 생명주기 상태이며 heartbeat 검사가 아닙니다. |
| `beatkeeper_worker_uptime_seconds` | Metrics가 초기화된 뒤의 경과 시간입니다. |
| `beatkeeper_tasks_active` | 부모가 결과를 처리하지 않은 제출 수입니다. |
| `beatkeeper_task_oldest_active_seconds` | 아직 결과를 받지 못한 제출 중 가장 오래된 경과 시간입니다. |
| `beatkeeper_tasks_total{outcome="success" 또는 "failure"}` | 확인된 결과의 누적 성공·실패 수입니다. |
| `beatkeeper_task_duration_seconds_count` / `_sum` | 확인된 실행 수와 제출-결과 처리 시간의 합입니다. Summary quantile은 제공하지 않습니다. |
| `beatkeeper_tasks_window{window_seconds="1" 또는 "60",outcome}` | 완전히 지난 1초 또는 60초 구간의 실제 완료 수입니다. |
| `beatkeeper_task_window_duration_seconds_sum` / `_max` | 같은 구간의 제출-결과 처리 시간 합계와 최댓값입니다. |

각 Task에는 `task="모듈명.qualified_name"` label이 붙습니다. 최근 구간은 현재 초를 제외한 `[floor(sampled_at)-구간초, floor(sampled_at))` 범위입니다. 따라서 현재 초에 발생한 완료는 누적 수치에는 반영되어도 최근 완료 구간에는 아직 포함되지 않습니다. 시작 직후에는 Metrics 시작 이후의 데이터만 있습니다.

## Status JSON과 한계

Status URL에 `Accept: application/json`을 정확히 지정하면 snapshot JSON을 반환합니다. 이외의 Accept 값은 HTML 화면을 반환합니다. Snapshot에는 `instance`, monotonic `sampled_at`, `uptime`, `running`, `window_end`, `tasks`가 포함됩니다. Task별 `active`, `success`, `failure`, `duration`, `oldest_active`, `windows`와 `"1"`, `"60"` 구간별 `success`, `failure`, `duration`, `max_duration`을 제공합니다. Status 화면은 같은 URL을 매초 조회하며, 조회 실패 때는 마지막 값을 유지하고 오래된 자료임을 표시합니다.

다음 제한을 고려하세요.

- `end(..., None)`인 제출 실패나 결과 유실은 활성 상태만 정리하며 완료 횟수와 시간 집계에서 제외됩니다.
- 직접 호출한 `Task.execute()`나 `pool.submit()`은 Worker 관찰 hook을 통과하지 않으므로 Metrics에 기록되지 않습니다.
- 값은 메모리에만 보관됩니다. Inspector를 다시 시작하면 instance 식별자와 누적 자료가 초기화되며 영구 이력은 제공하지 않습니다.
- ThreadPool과 ProcessPool에서 지표 의미는 같습니다. ProcessPool의 관측은 부모 Worker가 처리하는 결과 알림을 기준으로 합니다.

Task hook과 Worker 종료 순서는 [Task와 cron](task.md), 직접 풀을 종료하는 계약은 [실행 풀](pools.md)을 참고하세요.
