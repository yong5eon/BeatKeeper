from _thread import LockType
from dataclasses import (
	dataclass,
	field,
)
from math import floor
from threading import Lock
from time import monotonic
from typing import (
	Optional,
	TypedDict,
)
from uuid import uuid4

from ..Extension import (
	Extension,
	Response,
)
from ..Inspector import Inspector


class WindowSnapshot(TypedDict):
	success: int
	failure: int
	duration: float
	max_duration: float


class TaskSnapshot(TypedDict):
	active: int
	success: int
	failure: int
	duration: float
	oldest_active: float
	windows: dict[str, WindowSnapshot]


class MetricsSnapshot(TypedDict):
	instance: str
	sampled_at: float
	uptime: float
	running: bool
	window_end: int
	tasks: dict[str, TaskSnapshot]


@dataclass
class TaskMetrics:
	success: int = 0
	failure: int = 0
	duration: float = 0.0
	starts: dict[float, int] = field(default_factory=dict)
	buckets: dict[int, WindowSnapshot] = field(default_factory=dict)

	def prune(
		self,
		second: int,
	) -> None:
		for timestamp in tuple(self.buckets):
			if timestamp < second - 60:
				del self.buckets[timestamp]
		return

	def window(
		self,
		end: int,
		seconds: int,
	) -> WindowSnapshot:
		result: WindowSnapshot = {
			"success": 0,
			"failure": 0,
			"duration": 0.0,
			"max_duration": 0.0,
		}
		for second, bucket in self.buckets.items():
			if end - seconds <= second < end:
				result["success"] += bucket["success"]
				result["failure"] += bucket["failure"]
				result["duration"] += bucket["duration"]
				result["max_duration"] = max(
					result["max_duration"],
					bucket["max_duration"],
				)
		return result


def label(value: str) -> str:
	return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


class Metrics(Extension):
	"""
	부모 Worker의 제출 전부터 결과 수신까지를 관측한다.
	활성 실행에는 큐 대기가 포함되며 None 종료는 완료 집계에서 제외한다.
	"""

	def __init__(
		self,
		path: str = "/metrics",
	) -> None:
		super().__init__(path)
		self.lock: LockType = Lock()
		self.tasks: dict[str, TaskMetrics] = {}
		self.started_at: Optional[float] = None
		self.instance: str = ""
		return

	def start(
		self,
		inspector: Inspector,
	) -> None:
		worker = inspector.worker
		if worker is None:
			raise RuntimeError("Metrics requires an attached Worker")
		tasks: dict[str, TaskMetrics] = {}
		for task_type in worker.tasks:
			name: str = f"{task_type.__module__}.{task_type.__qualname__}"
			if name in tasks:
				raise ValueError("Duplicate Metrics task name: " + name)
			tasks[name] = TaskMetrics()
		with self.lock:
			self.started_at = monotonic()
			self.instance = uuid4().hex
			self.tasks = tasks
		return

	def begin(
		self,
		task: str,
	) -> float:
		with self.lock:
			if self.started_at is None:
				raise RuntimeError("Metrics has not been started")
			stats: TaskMetrics = self.tasks[task]
			started: float = monotonic()
			stats.starts[started] = stats.starts.get(started, 0) + 1
		return started

	def end(
		self,
		task: str,
		context: object,
		success: Optional[bool],
	) -> None:
		if not isinstance(context, float):
			raise TypeError("Metrics completion requires its begin timestamp")
		with self.lock:
			stats: TaskMetrics = self.tasks[task]
			remaining: int = stats.starts[context] - 1
			if remaining:
				stats.starts[context] = remaining
			else:
				del stats.starts[context]
			now: float = monotonic()
			second: int = floor(now)
			stats.prune(second)
			if success is not None:
				duration: float = now - context
				stats.success += int(success)
				stats.failure += int(not success)
				stats.duration += duration
				bucket: WindowSnapshot = stats.buckets.setdefault(
					second,
					{
						"success": 0,
						"failure": 0,
						"duration": 0.0,
						"max_duration": 0.0,
					},
				)
				bucket["success"] += int(success)
				bucket["failure"] += int(not success)
				bucket["duration"] += duration
				bucket["max_duration"] = max(
					bucket["max_duration"],
					duration,
				)
		return

	def snapshot(
		self,
		inspector: Inspector,
	) -> MetricsSnapshot:
		"""
		현재 초를 제외한 직전 1초·60초와 누적 정보를 독립된 사본으로 반환한다.
		"""
		with self.lock:
			if self.started_at is None:
				raise RuntimeError("Metrics has not been started")
			now: float = monotonic()
			end: int = floor(now)
			tasks: dict[str, TaskSnapshot] = {}
			for name, stats in self.tasks.items():
				stats.prune(end)
				tasks[name] = {
					"active": sum(stats.starts.values()),
					"success": stats.success,
					"failure": stats.failure,
					"duration": stats.duration,
					"oldest_active": now - min(stats.starts) if stats.starts else 0.0,
					"windows": {
						str(seconds): stats.window(end, seconds)
						for seconds in (
							1,
							60,
						)
					},
				}
			return {
				"instance": self.instance,
				"sampled_at": now,
				"uptime": now - self.started_at,
				"running": inspector.running,
				"window_end": end,
				"tasks": tasks,
			}

	def render(
		self,
		inspector: Inspector,
	) -> str:
		snapshot: MetricsSnapshot = self.snapshot(inspector)
		lines: list[str] = [
			"# HELP beatkeeper_worker_running Worker lifecycle is running, not a heartbeat probe.",
			"# TYPE beatkeeper_worker_running gauge",
			f'beatkeeper_worker_running {int(snapshot["running"])}',
			"# HELP beatkeeper_worker_uptime_seconds Seconds since Metrics initialization.",
			"# TYPE beatkeeper_worker_uptime_seconds gauge",
			f'beatkeeper_worker_uptime_seconds {snapshot["uptime"]}',
			"# HELP beatkeeper_tasks_active Submitted executions awaiting parent outcome processing.",
			"# TYPE beatkeeper_tasks_active gauge",
			"# HELP beatkeeper_tasks_total Executions with a known success or failure outcome.",
			"# TYPE beatkeeper_tasks_total counter",
			"# HELP beatkeeper_task_duration_seconds Submission-to-parent-outcome duration including queue wait and hooks.",
			"# TYPE beatkeeper_task_duration_seconds summary",
			"# HELP beatkeeper_task_oldest_active_seconds Age of the oldest unfinished submission.",
			"# TYPE beatkeeper_task_oldest_active_seconds gauge",
			"# HELP beatkeeper_tasks_window Completions in fully elapsed one or sixty second windows.",
			"# TYPE beatkeeper_tasks_window gauge",
			"# HELP beatkeeper_task_window_duration_seconds_sum Duration sum of window completions.",
			"# TYPE beatkeeper_task_window_duration_seconds_sum gauge",
			"# HELP beatkeeper_task_window_duration_seconds_max Maximum duration of window completions.",
			"# TYPE beatkeeper_task_window_duration_seconds_max gauge",
		]
		for task, stats in snapshot["tasks"].items():
			labels: str = 'task="' + label(task) + '"'
			lines.extend((
				f'beatkeeper_tasks_active{{{labels}}} {stats["active"]}',
				f'beatkeeper_tasks_total{{{labels},outcome="success"}} {stats["success"]}',
				f'beatkeeper_tasks_total{{{labels},outcome="failure"}} {stats["failure"]}',
				f'beatkeeper_task_duration_seconds_count{{{labels}}} {stats["success"] + stats["failure"]}',
				f'beatkeeper_task_duration_seconds_sum{{{labels}}} {stats["duration"]}',
				f'beatkeeper_task_oldest_active_seconds{{{labels}}} {stats["oldest_active"]}',
			))
			for seconds, window in stats["windows"].items():
				window_labels: str = labels + ',window_seconds="' + seconds + '"'
				lines.extend((
					f'beatkeeper_tasks_window{{{window_labels},outcome="success"}} {window["success"]}',
					f'beatkeeper_tasks_window{{{window_labels},outcome="failure"}} {window["failure"]}',
					f'beatkeeper_task_window_duration_seconds_sum{{{window_labels}}} {window["duration"]}',
					f'beatkeeper_task_window_duration_seconds_max{{{window_labels}}} {window["max_duration"]}',
				))
		return "\n".join(lines) + "\n"

	def __call__(
		self,
		inspector: Inspector,
	) -> Response:
		return Response(
			body=self.render(inspector).encode("utf-8"),
			content_type="text/plain; version=0.0.4; charset=utf-8",
		)
