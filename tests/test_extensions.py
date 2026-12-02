from contextlib import redirect_stdout
from http.client import (
	HTTPConnection,
	HTTPResponse,
)
from importlib import import_module
from io import StringIO
from json import loads
from types import ModuleType
from unittest import TestCase
from unittest.mock import patch

from BeatKeeper import (
	Inspector,
	ProcessPool,
	Properties,
	Task,
	ThreadPool,
	Worker,
)
from BeatKeeper.Extensions import (
	Metrics,
	Ping,
	Status,
)
from BeatKeeper.Extensions.Metrics import MetricsSnapshot


metrics_module: ModuleType = import_module("BeatKeeper.Extensions.Metrics")
worker_module: ModuleType = import_module("BeatKeeper.Worker")


class MetricsJob(
	Task,
	properties=Properties(),
):
	def run(self) -> None:
		return


class FailedMetricsJob(
	Task,
	properties=Properties(),
):
	def run(self) -> None:
		raise ValueError("metrics task failed")


class MetricsTests(TestCase):
	def setUp(self) -> None:
		self.metrics: Metrics = Metrics()
		self.inspector: Inspector = Inspector(exts=(self.metrics,))
		self.worker: Worker = Worker(ThreadPool(max=1), inspector=self.inspector)
		self.worker.register(MetricsJob)
		self.inspector.worker = self.worker
		self.name: str = f"{MetricsJob.__module__}.{MetricsJob.__qualname__}"
		with patch.object(metrics_module, "monotonic", return_value=100.0):
			self.metrics.start(self.inspector)
		return

	def test_known_outcomes_unknown_cleanup_and_snapshot_copy(self) -> None:
		with patch.object(metrics_module, "monotonic", return_value=100.0):
			first: float = self.metrics.begin(self.name)
			second: float = self.metrics.begin(self.name)
		with patch.object(metrics_module, "monotonic", return_value=101.5):
			before: MetricsSnapshot = self.metrics.snapshot(self.inspector)
			self.assertEqual(before["tasks"][self.name]["active"], 2)
			self.assertEqual(before["tasks"][self.name]["oldest_active"], 1.5)
			self.metrics.end(self.name, first, True)
		with patch.object(metrics_module, "monotonic", return_value=102.0):
			self.metrics.end(self.name, second, False)
			unknown: float = self.metrics.begin(self.name)
		with patch.object(metrics_module, "monotonic", return_value=103.0):
			self.metrics.end(self.name, unknown, None)
			snapshot: MetricsSnapshot = self.metrics.snapshot(self.inspector)
			rendered: str = self.metrics.render(self.inspector)
		stats = snapshot["tasks"][self.name]
		self.assertEqual(stats["active"], 0)
		self.assertEqual(stats["success"], 1)
		self.assertEqual(stats["failure"], 1)
		self.assertEqual(stats["duration"], 3.5)
		self.assertEqual(stats["windows"]["60"]["duration"], 3.5)
		self.assertEqual(before["tasks"][self.name]["success"], 0)
		self.assertEqual(before["tasks"][self.name]["active"], 2)
		self.assertIn(f'beatkeeper_task_duration_seconds_sum{{task="{self.name}"}} 3.5\n', rendered)
		self.assertIn(f'beatkeeper_tasks_total{{task="{self.name}",outcome="failure"}} 1\n', rendered)
		return

	def test_fully_elapsed_windows_boundaries_and_pruning(self) -> None:
		for start, end, success in (
			(100.0, 100.5, True),
			(159.0, 159.5, False),
			(160.0, 160.5, True),
		):
			with patch.object(metrics_module, "monotonic", return_value=start):
				context: float = self.metrics.begin(self.name)
			with patch.object(metrics_module, "monotonic", return_value=end):
				self.metrics.end(self.name, context, success)
		with patch.object(metrics_module, "monotonic", return_value=160.9):
			stats = self.metrics.snapshot(self.inspector)["tasks"][self.name]
		self.assertEqual(stats["success"], 2)
		self.assertEqual(stats["windows"]["1"]["failure"], 1)
		self.assertEqual(stats["windows"]["1"]["success"], 0)
		self.assertEqual(stats["windows"]["60"]["success"], 1)
		self.assertEqual(stats["windows"]["60"]["duration"], 1.0)
		self.assertEqual(stats["windows"]["60"]["max_duration"], 0.5)
		with patch.object(metrics_module, "monotonic", return_value=161.0):
			stats = self.metrics.snapshot(self.inspector)["tasks"][self.name]
		self.assertEqual(stats["windows"]["60"]["success"], 1)
		self.assertEqual(stats["windows"]["1"]["success"], 1)
		with patch.object(metrics_module, "monotonic", return_value=221.0):
			stats = self.metrics.snapshot(self.inspector)["tasks"][self.name]
		self.assertEqual(stats["windows"]["60"]["duration"], 0.0)
		self.assertEqual(stats["duration"], 1.5)
		return

	def test_labels_and_unstarted_observation(self) -> None:
		original: str = MetricsJob.__qualname__
		try:
			MetricsJob.__qualname__ = 'Job"\\\n'
			self.metrics.start(self.inspector)
			text: str = self.metrics.render(self.inspector)
			self.assertIn('task="' + MetricsJob.__module__ + '.Job\\"\\\\\\n"', text)
		finally:
			MetricsJob.__qualname__ = original
		with self.assertRaisesRegex(RuntimeError, "not been started"):
			Metrics().snapshot(self.inspector)
		with self.assertRaisesRegex(RuntimeError, "not been started"):
			Metrics().begin(self.name)
		with self.assertRaises(TypeError):
			self.metrics.end(self.name, object(), True)
		return


class StatusHTTPTests(TestCase):
	def test_http_shared_snapshot_and_safe_html(self) -> None:
		metrics: Metrics = Metrics("/measure")
		status: Status = Status("/view", title='<script>&"${status_description}', description="<b>설명</b>")
		inspector: Inspector = Inspector(
			port=0,
			exts=(
				status,
				Ping(),
				metrics,
			),
		)
		worker: Worker = Worker(ThreadPool(max=1), inspector=inspector)
		worker.register(MetricsJob)
		inspector.start(worker)
		try:
			worker.running.set()
			name: str = f"{MetricsJob.__module__}.{MetricsJob.__qualname__}"
			with patch.object(metrics_module, "monotonic", return_value=100.0):
				metrics.start(inspector)
				contexts = inspector.begin(name)
			with patch.object(metrics_module, "monotonic", return_value=102.0):
				inspector.end(name, contexts, True)
			assert inspector.server is not None
			connection: HTTPConnection = HTTPConnection("127.0.0.1", inspector.server.server_port, timeout=2)
			try:
				with patch.object(metrics_module, "monotonic", return_value=103.0):
					connection.request("GET", "/view", headers={"Accept": "application/json"})
					response: HTTPResponse = connection.getresponse()
					snapshot = loads(response.read())
					self.assertEqual(response.status, 200)
					self.assertEqual(snapshot, metrics.snapshot(inspector))
					connection.request("GET", "/measure")
					response = connection.getresponse()
					self.assertIn(b"beatkeeper_worker_running 1\n", response.read())
					self.assertIn("version=0.0.4", response.getheader("Content-Type", ""))
				connection.request("GET", "/view")
				response = connection.getresponse()
				page: str = response.read().decode("utf-8")
				self.assertIn("&lt;script&gt;&amp;&quot;${status_description}", page)
				self.assertIn("&lt;b&gt;설명&lt;/b&gt;", page)
				self.assertIn("window.location.pathname", page)
				self.assertIn("textContent", page)
				self.assertIn("connect-src 'self'", response.getheader("Content-Security-Policy", ""))
				connection.request("HEAD", "/view")
				response = connection.getresponse()
				self.assertEqual(response.read(), b"")
				self.assertEqual(response.getheader("Content-Length"), str(len(page.encode("utf-8"))))
				connection.request("GET", "/ping")
				response = connection.getresponse()
				self.assertEqual(loads(response.read())["status"], "ok")
				worker.stop()
				connection.request("GET", "/view", headers={"Accept": "application/json"})
				response = connection.getresponse()
				self.assertFalse(loads(response.read())["running"])
			finally:
				connection.close()
		finally:
			inspector.stop()
			worker.executor.shutdown()
		return

	def test_metrics_dependency_errors_before_bind(self) -> None:
		for extensions in (
			(Status(),),
			(
				Metrics(),
				Metrics("/second"),
				Status(),
			),
		):
			inspector: Inspector = Inspector(port=0, exts=extensions)
			worker: Worker = Worker(ThreadPool(max=1), inspector=inspector)
			with self.assertRaisesRegex(ValueError, "exactly one"):
				inspector.start(worker)
			self.assertIsNone(inspector.server)
			worker.executor.shutdown()
		with self.assertRaisesRegex(RuntimeError, "not been started"):
			Status()(Inspector())
		with self.assertRaises(ValueError):
			Status(title="")
		return


class MetricsPoolTests(TestCase):
	def clock(self) -> float:
		return self.ticks.pop() if self.ticks else 60.0

	def stop_worker(
		self,
		delay: float,
	) -> bool:
		self.worker.stop()
		return True

	def test_parent_observation_and_shutdown_drain_for_both_pools(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			for task_type, success in (
				(MetricsJob, True),
				(FailedMetricsJob, False),
			):
				with self.subTest(pool=pool_type.__name__, success=success):
					metrics: Metrics = Metrics()
					status: Status = Status()
					inspector: Inspector = Inspector(
						port=0,
						exts=(
							metrics,
							status,
							Ping(),
						),
					)
					self.worker: Worker = Worker(pool_type(max=1), inspector=inspector)
					self.worker.register(task_type)
					self.ticks: list[float] = [0.0]
					with (
						redirect_stdout(StringIO()),
						patch.object(worker_module, "time", side_effect=self.clock),
						patch.object(self.worker.stopped, "wait", side_effect=self.stop_worker),
					):
						if success:
							self.worker.run()
						else:
							with self.assertRaisesRegex(ValueError, "metrics task failed"):
								self.worker.run()
					snapshot: MetricsSnapshot = metrics.snapshot(inspector)
					name: str = f"{task_type.__module__}.{task_type.__qualname__}"
					stats = snapshot["tasks"][name]
					self.assertEqual(stats["active"], 0)
					self.assertEqual(stats["success"], int(success))
					self.assertEqual(stats["failure"], int(not success))
					self.assertGreater(stats["duration"], 0)
					self.assertFalse(snapshot["running"])
					status_snapshot = loads(status.handle(inspector, {"HTTP_ACCEPT": "application/json"}).body)
					self.assertEqual(status_snapshot["tasks"], snapshot["tasks"])
		return
