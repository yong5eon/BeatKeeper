# Metrics and Status

`Metrics` observes outcomes of Tasks submitted by an Inspector-attached Worker in the parent process and provides a Prometheus text endpoint. `Status` presents the same data as a JSON API and HTML page. For Inspector configuration, see [Inspector and Ping](inspector.en.md).

한국어: [Metrics와 Status](metrics.md)

## Prerequisites and run

Install BeatKeeper on Python 3.10 or later. From the project root, run `python -m pip install --editable .`, then `python samples/sample.py`. The sample registers `Ping`, `Metrics`, and `Status` with an `Inspector` and uses `ProcessPool`. In another terminal, try:

```shell
curl http://127.0.0.1:9999/metrics
curl -H "Accept: application/json" http://127.0.0.1:9999/status
```

The first request prints Prometheus 0.0.4 text with the `beatkeeper_` prefix. The second returns the Metrics snapshot as JSON. Open `http://127.0.0.1:9999/status` in a browser to see the Status page, which refreshes every second. These endpoints are available only while the sample is running.

The default paths are `/metrics` and `/status`; they can be changed with `Metrics("/measure")` and `Status("/view")`. `Status` requires exactly one registered `Metrics` extension. If there are none or more than one, startup fails before the HTTP server is opened. Registration order does not matter.

## What is measured

Metrics measures from just before Worker submission until the parent processes the outcome. The duration includes pool queue wait, Task setup/run/complete/error hooks, and outcome-receipt delay; it is not just the Task function's runtime. Only outcomes known to be successful or failed contribute to cumulative outcomes and durations.

| Metric | Meaning |
| --- | --- |
| `beatkeeper_worker_running` | Worker lifecycle state as reported by Inspector; it is not a heartbeat probe. |
| `beatkeeper_worker_uptime_seconds` | Elapsed time since Metrics initialization. |
| `beatkeeper_tasks_active` | Submissions whose outcomes have not been processed by the parent. |
| `beatkeeper_task_oldest_active_seconds` | Age of the oldest submission still awaiting an outcome. |
| `beatkeeper_tasks_total{outcome="success" or "failure"}` | Cumulative count of known successful and failed outcomes. |
| `beatkeeper_task_duration_seconds_count` / `_sum` | Count and sum of submission-to-outcome durations. No Summary quantiles are provided. |
| `beatkeeper_tasks_window{window_seconds="1" or "60",outcome}` | Actual completions in fully elapsed 1-second or 60-second windows. |
| `beatkeeper_task_window_duration_seconds_sum` / `_max` | Duration sum and maximum for completions in the same window. |

Each Task uses the `task="module.qualified_name"` label. Recent windows exclude the current second and cover `[floor(sampled_at)-window_seconds, floor(sampled_at))`. A completion in the current second is therefore included in cumulative values before it appears in a recent window. Immediately after startup, only data since Metrics initialization is available.

## Status JSON and limitations

Send the exact `Accept: application/json` header to the Status URL to receive the snapshot JSON. Other Accept values return HTML. The snapshot contains `instance`, monotonic `sampled_at`, `uptime`, `running`, `window_end`, and `tasks`. Each Task has `active`, `success`, `failure`, `duration`, `oldest_active`, and `windows`; the `"1"` and `"60"` windows each include `success`, `failure`, `duration`, and `max_duration`. The Status page requests the same URL every second. If a request fails, it keeps the last values and marks them as stale.

Keep these limits in mind:

- `end(..., None)`, used for submission failures or lost outcomes, clears active state but is excluded from completion and duration totals.
- Direct calls to `Task.execute()` or `pool.submit()` bypass Worker observation hooks and are not recorded.
- Values are held in memory only. Restarting the Inspector resets its instance identifier and cumulative data; persistent history is not provided.
- Metrics have the same meaning with ThreadPool and ProcessPool. With ProcessPool, observation is based on outcomes handled by the parent Worker.

See [Tasks and cron](task.en.md) for Task hooks and Worker shutdown order, and [Execution pools](pools.en.md) for direct pool shutdown behavior.
