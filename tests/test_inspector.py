from contextlib import redirect_stdout
from http.client import (
	HTTPConnection,
	HTTPResponse,
)
from importlib import import_module
from io import StringIO
from json import loads
from signal import SIGINT
from socket import create_connection
from threading import (
	Event,
	Thread,
)
from types import ModuleType
from typing import (
	Callable,
	Optional,
)
from unittest import TestCase
from unittest.mock import patch
from wsgiref.simple_server import WSGIServer

from BeatKeeper import (
	Extension,
	Inspector,
	ProcessPool,
	Properties,
	Response,
	Task,
	ThreadPool,
	Worker,
	WorkerCleanup,
	WorkerSetup,
)
from BeatKeeper.Extension import Response as ExtensionResponse
from BeatKeeper.Extensions import Ping


inspector_module: ModuleType = import_module("BeatKeeper.Inspector")
worker_module: ModuleType = import_module("BeatKeeper.Worker")


class InspectorJob(
	Task,
	properties=Properties(),
):
	def run(self) -> None:
		return


class FailedInspectorJob(
	Task,
	properties=Properties(),
):
	def run(self) -> None:
		raise ValueError("execution failed")


class SignallingFailureJob(
	Task,
	properties=Properties(),
):
	finished: Event = Event()

	def run(self) -> None:
		self.finished.set()
		raise ValueError("later execution failed")


class RecordingExtension(Extension):
	def __init__(
		self,
		fail_end: bool = False,
		path: str = "/record",
	) -> None:
		super().__init__(path)
		# 부모에만 남아야 하며 ProcessPool로 pickle할 수 없는 context다.
		self.context: Event = Event()
		self.events: list[str] = []
		self.outcomes: list[tuple[str, object, Optional[bool]]] = []
		self.fail_end: bool = fail_end
		self.multithread: Optional[bool] = None
		return

	def start(
		self,
		inspector: Inspector,
	) -> None:
		self.events.append("start")
		return

	def begin(
		self,
		task: str,
	) -> object:
		self.events.append("begin")
		return self.context

	def end(
		self,
		task: str,
		context: object,
		success: Optional[bool],
	) -> None:
		self.events.append("end")
		self.outcomes.append((
			task,
			context,
			success,
		))
		if self.fail_end:
			raise RuntimeError("end failed")
		return

	def __call__(
		self,
		inspector: Inspector,
	) -> Response:
		return Response(
			"201 Created",
			"응답".encode("utf-8"),
			"text/plain; charset=utf-8",
			((
				"X-Extension",
				"record",
			),),
		)

	def handle(
		self,
		inspector: Inspector,
		environ: dict[str, object],
	) -> Response:
		self.multithread = environ["wsgi.multithread"] is True
		return super().handle(inspector, environ)


class BlockingExtension(Extension):
	def __init__(self) -> None:
		super().__init__("/block")
		self.entered: Event = Event()
		self.release: Event = Event()
		return

	def __call__(
		self,
		inspector: Inspector,
	) -> Response:
		self.entered.set()
		if not self.release.wait(3):
			raise TimeoutError("request was not released")
		return Response(body=b"released")


class StopExtension(RecordingExtension):
	def start(
		self,
		inspector: Inspector,
	) -> None:
		super().start(inspector)
		self.inspector: Inspector = inspector
		return

	def begin(
		self,
		task: str,
	) -> object:
		context: object = super().begin(task)
		worker: Optional[Worker] = self.inspector.worker
		if worker is None:
			raise RuntimeError("Inspector가 Worker에 연결되지 않았습니다")
		worker.stop()
		return context


class SetupCallback(WorkerSetup):
	def __init__(
		self,
		callback: Callable[[Worker], None],
	) -> None:
		self.callback: Callable[[Worker], None] = callback
		return

	def __call__(
		self,
		worker: Worker,
	) -> None:
		self.callback(worker)
		return


class CleanupCallback(WorkerCleanup):
	def __init__(
		self,
		callback: Callable[[Worker], None],
	) -> None:
		self.callback: Callable[[Worker], None] = callback
		return

	def __call__(
		self,
		worker: Worker,
	) -> None:
		self.callback(worker)
		return


class InspectorHTTPTests(TestCase):
	def setUp(self) -> None:
		self.record: RecordingExtension = RecordingExtension()
		self.block: BlockingExtension = BlockingExtension()
		self.inspector: Inspector = Inspector(
			port=0,
			exts=(
				self.record,
				self.block,
				Ping(),
				RecordingExtension(path="/encoded%20space"),
				RecordingExtension(path="/한글"),
			),
		)
		self.worker: Worker = Worker(
			ThreadPool(max=1),
			inspector=self.inspector,
		)
		self.inspector.start(self.worker)
		self.addCleanup(self.inspector.stop)
		server: Optional[WSGIServer] = self.inspector.server
		assert server is not None
		self.assertEqual(server.server_address[0], "127.0.0.1")
		self.port: int = server.server_port
		return

	def request(
		self,
		path: str,
		method: str = "GET",
	) -> tuple[int, dict[str, str], bytes]:
		connection: HTTPConnection = HTTPConnection("127.0.0.1", self.port, timeout=2)
		try:
			connection.request(method, path)
			response: HTTPResponse = connection.getresponse()
			body: bytes = response.read()
			return (
				response.status,
				dict(response.getheaders()),
				body,
			)
		finally:
			connection.close()

	def request_block(self) -> None:
		try:
			self.assertEqual(self.request("/block")[0], 200)
		except BaseException as error:
			self.failures.append(error)
		return

	def test_routing_headers_head_and_methods(self) -> None:
		self.assertIs(Response, ExtensionResponse)
		self.assertFalse(hasattr(import_module("BeatKeeper"), "Ping"))
		self.assertEqual(self.inspector.host, "127.0.0.1")
		self.assertEqual(self.record.events, ["start"])
		status, headers, body = self.request("/record?ignored=yes")
		self.assertEqual(status, 201)
		self.assertTrue(self.record.multithread)
		self.assertEqual(body, "응답".encode("utf-8"))
		self.assertEqual(headers["X-Extension"], "record")
		self.assertEqual(headers["Content-Type"], "text/plain; charset=utf-8")
		self.assertEqual(headers["Content-Length"], str(len(body)))
		self.assertEqual(headers["Cache-Control"], "no-store")
		status, head_headers, head_body = self.request("/record", "HEAD")
		self.assertEqual(status, 201)
		self.assertEqual(head_body, b"")
		self.assertEqual(head_headers["Content-Length"], headers["Content-Length"])
		self.assertEqual(self.request("/missing")[0], 404)
		self.assertEqual(self.request("/missing", "HEAD")[2], b"")
		status, headers, body = self.request("/record", "POST")
		self.assertEqual(status, 405)
		self.assertEqual(headers["Allow"], "GET, HEAD")
		self.assertTrue(body)
		return

	def test_encoded_and_unicode_routes(self) -> None:
		for path in (
			"/encoded%20space",
			"/%ED%95%9C%EA%B8%80",
		):
			with self.subTest(path=path):
				self.assertEqual(self.request(path)[0], 201)
		return

	def test_ping_start_running_stop_and_server_close(self) -> None:
		status, headers, body = self.request("/ping")
		self.assertEqual(status, 503)
		self.assertEqual(loads(body), {"status": "unavailable"})
		self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
		self.worker.running.set()
		status, _, body = self.request("/ping")
		self.assertEqual(status, 200)
		self.assertEqual(loads(body), {"status": "ok"})
		self.worker.stop()
		self.assertEqual(self.request("/ping")[0], 503)
		self.inspector.stop()
		with self.assertRaises(OSError):
			with create_connection(("127.0.0.1", self.port), timeout=0.2):
				self.fail("Inspector still accepts connections")
		return

	def test_requests_are_concurrent(self) -> None:
		self.failures: list[BaseException] = []
		thread: Thread = Thread(target=self.request_block)
		thread.start()
		try:
			self.assertTrue(self.block.entered.wait(2))
			self.assertEqual(self.request("/ping")[0], 503)
		finally:
			self.block.release.set()
			thread.join(3)
		self.assertFalse(thread.is_alive())
		self.assertEqual(self.failures, [])
		return

	def test_path_validation(self) -> None:
		for path in (
			"relative",
			"//host/path",
			"/ping?x=1",
			"/ping#fragment",
		):
			with self.subTest(path=path):
				with self.assertRaises(ValueError):
					Extension(path)
		with self.assertRaises(ValueError):
			Inspector(exts=(
				Ping(),
				Ping(),
			))
		with self.assertRaises(ValueError):
			Inspector(exts=(
				RecordingExtension(path="/a b"),
				RecordingExtension(path="/a%20b"),
			))
		return


class InspectorWorkerTests(TestCase):
	def test_signal_stop_is_safe_during_submission(self) -> None:
		inspector: Inspector = Inspector(exts=(Ping(),))
		worker: Worker = Worker(ThreadPool(max=1), inspector=inspector)
		inspector.worker = worker
		worker.running.set()
		with worker.lock:
			worker.stop(SIGINT, None)
		self.assertFalse(inspector.running)
		with redirect_stdout(StringIO()):
			worker.run()
		self.assertTrue(worker.stopped.is_set())
		self.assertTrue(worker.executor.closed)
		return

	def clock(self) -> float:
		return self.ticks.pop() if self.ticks else 60.0

	def stop_worker(self, delay: float) -> bool:
		self.current_worker.stop()
		return True

	def request_ping(self) -> int:
		server: Optional[WSGIServer] = self.current_inspector.server
		assert server is not None
		connection: HTTPConnection = HTTPConnection(
			"127.0.0.1",
			server.server_port,
			timeout=2,
		)
		try:
			connection.request("GET", "/ping")
			response: HTTPResponse = connection.getresponse()
			response.read()
			return response.status
		finally:
			connection.close()

	def lifecycle_setup(self, worker: Worker) -> None:
		self.assertIsNone(self.current_inspector.server)
		self.events.append("setup")
		return

	def lifecycle_cleanup(self, worker: Worker) -> None:
		self.assertTrue(self.current_pool.closed)
		self.assertIsNone(self.current_inspector.server)
		self.events.append("cleanup")
		return

	def lifecycle_start(self, worker: Worker) -> None:
		self.events.append("inspector")
		self.original_start(worker)
		self.statuses.append(self.request_ping())
		return

	def lifecycle_wait(self, delay: float) -> bool:
		self.statuses.append(self.request_ping())
		self.current_worker.stop()
		self.statuses.append(self.request_ping())
		return True

	def fail_cleanup(self, worker: Worker) -> None:
		raise RuntimeError("cleanup failed")

	def failed_setup(self, worker: Worker) -> None:
		self.events.append("setup")
		raise self.setup_failure

	def failed_cleanup(self, worker: Worker) -> None:
		self.events.append("cleanup")
		raise RuntimeError("cleanup failed")

	def mark_cleanup(self, worker: Worker) -> None:
		self.cleaned.append(True)
		return

	def failed_observer(self, message: tuple[Optional[int], bool, object]) -> None:
		self.observed.append(message)
		raise RuntimeError("observer failed")

	def wait_for_later_failure(self, delay: float) -> bool:
		if not SignallingFailureJob.finished.wait(3):
			raise TimeoutError("실패 작업이 완료되지 않았습니다")
		return False

	def run_one_minute(
		self,
		worker: Worker,
	) -> None:
		self.ticks: list[float] = [0.0]
		self.current_worker: Worker = worker

		with (
			redirect_stdout(StringIO()),
			patch.object(worker_module, "time", side_effect=self.clock),
			patch.object(worker.stopped, "wait", side_effect=self.stop_worker),
		):
			worker.run()
		return

	def test_worker_http_lifecycle_and_cleanup_order(self) -> None:
		inspector: Inspector = Inspector(port=0, exts=(Ping(),))
		pool: ThreadPool = ThreadPool(max=1)
		self.current_inspector: Inspector = inspector
		self.current_pool: ThreadPool = pool
		self.statuses: list[int] = []
		self.events: list[str] = []
		self.original_start: Callable[[Worker], None] = inspector.start

		worker: Worker = Worker(
			pool,
			setups=SetupCallback(self.lifecycle_setup),
			cleanups=CleanupCallback(self.lifecycle_cleanup),
			inspector=inspector,
		)
		self.current_worker = worker

		with (
			redirect_stdout(StringIO()),
			patch.object(inspector, "start", side_effect=self.lifecycle_start),
			patch.object(worker.stopped, "wait", side_effect=self.lifecycle_wait),
		):
			worker.run()
		self.assertEqual(self.statuses, [
			503,
			200,
			503,
		])
		self.assertEqual(self.events, [
			"setup",
			"inspector",
			"cleanup",
		])
		return

	def test_thread_and_process_stop_drain_parent_context(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type.__name__):
				extension: RecordingExtension = RecordingExtension()
				inspector: Inspector = Inspector(port=0, exts=(extension,))
				worker: Worker = Worker(pool_type(max=1), inspector=inspector)
				worker.register(InspectorJob)
				self.run_one_minute(worker)
				self.assertEqual(extension.events, [
					"start",
					"begin",
					"end",
				])
				self.assertEqual(extension.outcomes, [(
					f"{InspectorJob.__module__}.{InspectorJob.__qualname__}",
					extension.context,
					True,
				)])
				self.assertFalse(worker.active)
				self.assertFalse(worker.contexts)
				self.assertFalse(worker.running.is_set())
				self.assertIsNone(inspector.server)
		return

	def test_execution_failure_beats_end_and_cleanup_failure(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type.__name__):
				extension: RecordingExtension = RecordingExtension(fail_end=True)
				inspector: Inspector = Inspector(port=0, exts=(extension,))
				worker: Worker = Worker(
					pool_type(max=1),
					cleanups=CleanupCallback(self.fail_cleanup),
					inspector=inspector,
				)
				worker.register(FailedInspectorJob)
				with self.assertRaisesRegex(ValueError, "execution failed"):
					self.run_one_minute(worker)
				self.assertEqual(len(extension.outcomes), 1)
				self.assertIs(extension.outcomes[0][2], False)
				self.assertIsNone(inspector.server)
		return

	def test_later_task_failure_beats_earlier_end_failure(self) -> None:
		SignallingFailureJob.finished.clear()
		extension: RecordingExtension = RecordingExtension(fail_end=True)
		worker: Worker = Worker(
			ThreadPool(max=1),
			inspector=Inspector(port=0, exts=(extension,)),
		)
		worker.register(InspectorJob)
		worker.register(SignallingFailureJob)
		self.ticks = [0.0]
		with (
			redirect_stdout(StringIO()),
			patch.object(worker_module, "time", side_effect=self.clock),
			patch.object(worker.stopped, "wait", side_effect=self.wait_for_later_failure),
		):
			with self.assertRaisesRegex(ValueError, "later execution failed"):
				worker.run()
		self.assertEqual(
			[outcome[2] for outcome in extension.outcomes],
			[True, False],
		)
		return

	def test_submit_failure_is_unknown_and_original_error_is_preserved(self) -> None:
		extension: RecordingExtension = RecordingExtension(fail_end=True)
		inspector: Inspector = Inspector(port=0, exts=(extension,))
		pool: ThreadPool = ThreadPool(max=1)
		worker: Worker = Worker(pool, inspector=inspector)
		worker.register(InspectorJob)
		failure: OSError = OSError("submit failed")
		with patch.object(pool, "submit", side_effect=failure):
			with self.assertLogs("Worker", level="ERROR") as captured:
				with self.assertRaises(OSError) as raised:
					self.run_one_minute(worker)
		self.assertEqual(captured.records[0].name, "Worker")
		self.assertIs(raised.exception, failure)
		self.assertEqual(len(extension.outcomes), 1)
		self.assertIsNone(extension.outcomes[0][2])
		self.assertFalse(worker.active)
		self.assertIsNone(inspector.server)
		return

	def test_begin_can_stop_worker_without_submitting(self) -> None:
		extension: StopExtension = StopExtension()
		worker: Worker = Worker(
			ThreadPool(max=1),
			inspector=Inspector(port=0, exts=(extension,)),
		)
		worker.register(InspectorJob)
		self.run_one_minute(worker)
		self.assertEqual(extension.events, [
			"start",
			"begin",
			"end",
		])
		self.assertIsNone(extension.outcomes[0][2])
		self.assertFalse(worker.active)
		return

	def test_common_receive_finishes_once(self) -> None:
		extension: RecordingExtension = RecordingExtension()
		inspector: Inspector = Inspector(exts=(extension,))
		pool: ThreadPool = ThreadPool(max=1)
		worker: Worker = Worker(pool, inspector=inspector)
		contexts: tuple[tuple[Extension, object], ...] = inspector.begin("job")
		worker.active[1] = InspectorJob
		worker.contexts[1] = contexts
		with patch.object(pool, "receive", side_effect=[
			(
				1,
				True,
				60.0,
			),
			None,
		]):
			worker.receive()
		self.assertEqual(len(extension.outcomes), 1)
		self.assertIs(extension.outcomes[0][2], True)
		self.assertFalse(worker.active)
		worker.active[2] = InspectorJob
		worker.contexts[2] = inspector.begin("job")
		failure: ValueError = ValueError("received failure")
		with patch.object(pool, "receive", return_value=(
			2,
			False,
			failure,
		)):
			with self.assertRaises(ValueError) as raised:
				worker.receive()
		self.assertIs(raised.exception, failure)
		self.assertEqual(len(extension.outcomes), 2)
		self.assertIs(extension.outcomes[1][2], False)
		self.assertFalse(worker.active)
		return

	def test_lost_outcome_is_unknown(self) -> None:
		extension: RecordingExtension = RecordingExtension()
		inspector: Inspector = Inspector(port=0, exts=(extension,))
		pool: ThreadPool = ThreadPool(max=1)
		worker: Worker = Worker(pool, inspector=inspector)
		worker.register(InspectorJob)
		with (
			patch.object(pool, "submit", return_value=7),
			patch.object(pool, "shutdown"),
		):
			with self.assertRaisesRegex(RuntimeError, "outcomes were received"):
				self.run_one_minute(worker)
		self.assertEqual(len(extension.outcomes), 1)
		self.assertIsNone(extension.outcomes[0][2])
		return

	def test_startup_failures_cleanup_and_original_priority(self) -> None:
		self.events: list[str] = []
		self.setup_failure: ValueError = ValueError("setup failed")

		inspector: Inspector = Inspector(port=0, exts=(Ping(),))
		pool: ThreadPool = ThreadPool(max=1)
		worker: Worker = Worker(
			pool,
			setups=SetupCallback(self.failed_setup),
			cleanups=CleanupCallback(self.failed_cleanup),
			inspector=inspector,
		)
		with redirect_stdout(StringIO()):
			with self.assertRaises(ValueError) as raised:
				worker.run()
		self.assertIs(raised.exception, self.setup_failure)
		self.assertEqual(self.events, [
			"setup",
			"cleanup",
		])
		self.assertTrue(pool.closed)
		self.assertIsNone(inspector.server)
		return

	def test_bind_and_thread_start_failures_release_server(self) -> None:
		occupied: Inspector = Inspector(port=0)
		owner: Worker = Worker(ThreadPool(max=1))
		occupied.start(owner)
		self.addCleanup(occupied.stop)
		server: Optional[WSGIServer] = occupied.server
		assert server is not None
		for mode in (
			"bind",
			"thread",
		):
			with self.subTest(mode=mode):
				inspector: Inspector = Inspector(
					port=server.server_port if mode == "bind" else 0,
				)
				pool: ThreadPool = ThreadPool(max=1)
				self.cleaned: list[bool] = []

				worker: Worker = Worker(
					pool,
					cleanups=CleanupCallback(self.mark_cleanup),
					inspector=inspector,
				)
				if mode == "bind":
					with redirect_stdout(StringIO()):
						with self.assertRaises(OSError):
							worker.run()
				else:
					with (
						redirect_stdout(StringIO()),
						patch.object(inspector_module.Thread, "start", side_effect=RuntimeError("thread failed")),
					):
						with self.assertRaisesRegex(RuntimeError, "thread failed"):
							worker.run()
				self.assertEqual(self.cleaned, [True])
				self.assertTrue(pool.closed)
				self.assertIsNone(inspector.server)
				self.assertIsNone(inspector.thread)
		return

	def test_server_thread_failure_propagates_on_stop(self) -> None:
		inspector: Inspector = Inspector(port=0)
		worker: Worker = Worker(ThreadPool(max=1), inspector=inspector)
		failure: OSError = OSError("server failed")
		with self.assertLogs("Inspector", level="ERROR") as captured:
			with patch.object(inspector_module.ThreadedWSGIServer, "handle_request", side_effect=failure):
				inspector.start(worker)
				self.assertTrue(inspector.stopped.wait(2))
		self.assertEqual(captured.records[0].name, "Inspector")
		with self.assertRaises(OSError) as raised:
			inspector.stop()
		self.assertIs(raised.exception, failure)
		self.assertIsNone(inspector.server)
		return

	def test_extension_start_failure_still_cleans_worker(self) -> None:
		extension: RecordingExtension = RecordingExtension()
		inspector: Inspector = Inspector(port=0, exts=(extension,))
		pool: ThreadPool = ThreadPool(max=1)
		self.cleaned: list[bool] = []

		worker: Worker = Worker(
			pool,
			cleanups=CleanupCallback(self.mark_cleanup),
			inspector=inspector,
		)
		with (
			redirect_stdout(StringIO()),
			patch.object(extension, "start", side_effect=ValueError("extension start failed")),
		):
			with self.assertRaisesRegex(ValueError, "extension start failed"):
				worker.run()
		self.assertEqual(self.cleaned, [True])
		self.assertTrue(pool.closed)
		self.assertIsNone(inspector.server)
		return

	def test_partial_begin_failure_finishes_prepared_context(self) -> None:
		first: RecordingExtension = RecordingExtension(fail_end=True)
		second: RecordingExtension = RecordingExtension(path="/second")
		inspector: Inspector = Inspector(exts=(
			first,
			second,
		))
		failure: ValueError = ValueError("begin failed")
		with (
			patch.object(second, "begin", side_effect=failure),
			patch.object(inspector, "logger") as logger,
		):
			with self.assertRaises(ValueError) as raised:
				inspector.begin("module.Job")
		logger.exception.assert_called_once_with("Inspector begin 실패 처리 중 end hook이 실패했습니다")
		self.assertIs(raised.exception, failure)
		self.assertEqual(first.outcomes, [(
			"module.Job",
			first.context,
			None,
		)])
		self.assertFalse(second.outcomes)
		return

	def test_end_failure_runs_remaining_extensions_and_propagates(self) -> None:
		first: RecordingExtension = RecordingExtension(fail_end=True)
		second: RecordingExtension = RecordingExtension(path="/second")
		inspector: Inspector = Inspector(port=0, exts=(
			first,
			second,
		))
		worker: Worker = Worker(ThreadPool(max=1), inspector=inspector)
		worker.register(InspectorJob)
		with self.assertRaisesRegex(RuntimeError, "end failed"):
			self.run_one_minute(worker)
		for extension in (
			first,
			second,
		):
			self.assertEqual(len(extension.outcomes), 1)
			self.assertIs(extension.outcomes[0][2], True)
		self.assertIsNone(inspector.server)
		return

	def test_inspector_rejects_legacy_shutdown_before_start(self) -> None:
		class LegacyPool(ThreadPool):
			def shutdown(self) -> None:
				super().shutdown()
				return

		pool: LegacyPool = LegacyPool(max=1)
		with self.assertRaises(TypeError):
			Worker(pool, inspector=Inspector(port=0))
		self.assertFalse(pool.started)
		# Inspector가 없을 때는 기존 무인자 종료 계약을 그대로 지원한다.
		worker: Worker = Worker(pool)
		worker.stop()
		with redirect_stdout(StringIO()):
			worker.run()
		self.assertTrue(pool.closed)
		return

	def test_shutdown_drains_after_observer_raises(self) -> None:
		pool: ThreadPool = ThreadPool(max=1)
		for task_type in (
			InspectorJob,
			FailedInspectorJob,
			InspectorJob,
		):
			pool.submit(Worker.execute, task_type)
		self.observed: list[tuple[Optional[int], bool, object]] = []

		with self.assertRaisesRegex(ValueError, "execution failed"):
			pool.shutdown(observer=self.failed_observer)
		self.assertEqual(len(self.observed), 3)
		self.assertFalse(pool.pending)
		self.assertTrue(pool.closed)
		return
