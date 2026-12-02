import unittest
from datetime import datetime
from importlib import import_module
from os import getpid
from pathlib import Path
from signal import (
	SIGINT,
	SIG_IGN,
	getsignal,
	raise_signal,
)
from tempfile import TemporaryDirectory
from threading import (
	Event,
	Lock,
	get_ident,
)
from types import ModuleType
from typing import Optional
from unittest.mock import patch

from BeatKeeper import (
	Properties,
	Task,
	TaskComplete,
	TaskError,
	TaskSetup,
	Pool,
	PoolCleanup,
	PoolSetup,
	ProcessPool,
	Inspector,
	ThreadPool,
	Worker,
)
from BeatKeeper.Executor import Executor
from BeatKeeper.Extensions import (
	Metrics,
	Ping,
	Status,
)
from samples.sample import (
	DailyTask,
	EveryFiveMinutesTask,
	HourlyTask,
	MonthlyTask,
	SampleTask,
	WeekdayTask,
	YearlyTask,
	main,
)


worker_module: ModuleType = import_module("BeatKeeper.Worker")
pool_module: ModuleType = import_module("BeatKeeper.Pool")
class PoolJob(
	Task,
	properties=Properties(),
):
	def run(self) -> str:
		return "result"


class MarkTaskError(TaskError):
	def __call__(self, task: Task, error: Exception) -> None:
		error.args = ("error hook: " + str(error),)
		return


class FailedPoolJob(
	Task,
	properties=Properties(),
	errors=MarkTaskError(),
):
	def run(self) -> None:
		raise ValueError("worker task failure")


class NonSerializableResultJob(
	Task,
	properties=Properties(),
):
	def run(self) -> object:
		return Lock()


class PrepareHook(TaskSetup):
	def __call__(self, task: Task) -> None:
		setattr(task, "prepared_by_hook", True)
		return


class ValidateHook(TaskComplete):
	def __call__(
		self,
		task: Task,
		result: object,
	) -> None:
		if not getattr(task, "prepared_by_hook", False) or result != "hook result":
			raise RuntimeError("Task hooks did not run")
		return


class HookPoolJob(
	Task,
	properties=Properties(),
	setups=PrepareHook(),
	completes=ValidateHook(),
):
	def run(self) -> str:
		if not getattr(self, "prepared_by_hook", False):
			raise RuntimeError("setup hook did not run")
		return "hook result"


class WritePoolSetup(PoolSetup):
	def __init__(
		self,
		directory: str,
		fail: bool = False,
	) -> None:
		self.directory: str = directory
		self.fail: bool = fail
		return

	def __call__(self) -> None:
		path: Path = Path(self.directory) / pool_environment_id()
		with path.open("a", encoding="utf-8") as stream:
			stream.write("setup\n")
		if self.fail:
			raise RuntimeError("pool setup failed")
		return


class WritePoolCleanup(PoolCleanup):
	def __init__(
		self,
		directory: str,
		label: str = "cleanup",
		fail: bool = False,
	) -> None:
		self.directory: str = directory
		self.label: str = label
		self.fail: bool = fail
		return

	def __call__(self) -> None:
		path: Path = Path(self.directory) / pool_environment_id()
		with path.open("a", encoding="utf-8") as stream:
			stream.write(self.label + "\n")
		if self.fail:
			raise RuntimeError("pool cleanup failed")
		return


def pool_environment_id() -> str:
	return f"{getpid()}-{get_ident()}"


def pool_identity() -> str:
	return "ready"


def ignores_interrupt() -> bool:
	ignored: bool = getsignal(SIGINT) == SIG_IGN
	raise_signal(SIGINT)
	return ignored


def fail_pool_task() -> str:
	raise ValueError("task failure")


def fail_observer(message: tuple[Optional[int], bool, object]) -> None:
	raise RuntimeError("observer failure")


def relay_failure(message: tuple[Optional[int], bool, object]) -> None:
	if not message[1]:
		if not isinstance(message[2], BaseException):
			raise TypeError("Pool failure is not an exception")
		raise message[2]
	return


def receive_result(pool: Pool, task_id: int) -> object:
	message: Optional[tuple[Optional[int], bool, object]] = pool.receive(timeout=30)
	if message is None or message[0] != task_id:
		raise RuntimeError("작업 완료 알림을 받지 못했습니다")
	if not message[1]:
		if not isinstance(message[2], BaseException):
			raise TypeError("작업 실패가 예외가 아닙니다")
		raise message[2]
	return message[2]


class Clock:
	def __init__(self) -> None:
		self.now: float = 0
		return

	def __call__(self) -> float:
		return self.now


class CapturingExecutor:
	def __init__(
		self,
		executor: Pool,
	) -> None:
		self.executor: Pool = executor
		self.submissions: list[int] = []
		self.received: int = 0
		self.closed: bool = False
		return

	def submit(
		self,
		fn: object,
		*args: object,
		**kwargs: object,
	) -> int:
		if not callable(fn):
			raise TypeError("실행할 수 없는 작업입니다")
		task_id: int = self.executor.submit(fn, *args, **kwargs)
		self.submissions.append(task_id)
		return task_id

	def receive(self) -> Optional[tuple[Optional[int], bool, object]]:
		message: Optional[tuple[Optional[int], bool, object]] = self.executor.receive()
		if message is not None:
			self.received += 1
		return message

	def shutdown(
		self,
	) -> None:
		self.executor.shutdown()
		self.closed = True
		return


class PoolEvent(Event):
	def __init__(
		self,
		clock: Clock,
		executor: CapturingExecutor,
	) -> None:
		super().__init__()
		self.clock: Clock = clock
		self.executor: CapturingExecutor = executor
		return

	def wait(
		self,
		timeout: Optional[float] = None,
	) -> bool:
		if not self.executor.submissions:
			self.clock.now = 60
		elif self.executor.received:
			self.set()
		else:
			super().wait(0.01)
		return self.is_set()


class PoolTests(unittest.TestCase):
	def test_shutdown_logs_with_concrete_executor_name(self) -> None:
		for executor in (
			Executor(max=1, setups=(), cleanups=()),
			Pool(max=1),
			ThreadPool(max=1),
			ProcessPool(max=1),
		):
			with self.subTest(executor=type(executor).__name__):
				executor.submit(pool_identity)
				with self.assertLogs(type(executor).__name__, level="ERROR") as captured:
					with self.assertRaisesRegex(RuntimeError, "observer failure"):
						executor.shutdown(observer=fail_observer)
				self.assertEqual(captured.records[0].name, type(executor).__name__)
		return

	def test_shutdown_does_not_log_relayed_task_failure_as_observer_failure(self) -> None:
		pool: ThreadPool = ThreadPool(max=1)
		pool.submit(fail_pool_task)
		with self.assertNoLogs("ThreadPool", level="ERROR"):
			with self.assertRaisesRegex(ValueError, "task failure"):
				pool.shutdown(observer=relay_failure)
		return

	def test_pool_max_and_cpu_default(self) -> None:
		for pool_type in (
			Pool,
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type):
				self.assertEqual(pool_type(max=3).size(), 3)
				self.assertEqual(pool_type(2).size(), 2)
				with patch.object(pool_module, "cpu_count", return_value=8):
					self.assertEqual(pool_type().size(), 8)
					self.assertEqual(pool_type(max=None).size(), 8)
				with patch.object(pool_module, "cpu_count", return_value=None):
					self.assertEqual(pool_type(max=None).size(), 1)
				for invalid in (
					0,
					-1,
					True,
					"2",
				):
					with self.assertRaises(ValueError):
						pool_type(max=invalid)
		return

	def test_sample_run_is_process_pool_compatible(self) -> None:
		with ProcessPool(max=1) as pool:
			for task, expected in (
				(SampleTask, "완료"),
				(EveryFiveMinutesTask, None),
				(HourlyTask, None),
				(DailyTask, None),
				(WeekdayTask, None),
				(MonthlyTask, None),
				(YearlyTask, None),
			):
				with self.subTest(task=task):
					task_id: int = pool.submit(Task.execute, task)
					self.assertEqual(receive_result(pool, task_id), expected)
		return

	def test_process_pool_child_ignores_sigint(self) -> None:
		with ProcessPool(max=1) as pool:
			previous = getsignal(SIGINT)
			task_id: int = pool.submit(ignores_interrupt)
			self.assertIs(
				getsignal(SIGINT),
				previous,
			)
			result: object = receive_result(
				pool,
				task_id,
			)
			self.assertIs(
				result,
				True,
			)
		return

	def test_sample_schedules_and_registration(self) -> None:
		for task, matches, misses in (
			(SampleTask, datetime(2024, 1, 1, 9, 1), datetime(2024, 1, 1, 9, 2)),
			(EveryFiveMinutesTask, datetime(2024, 1, 1, 9, 5), datetime(2024, 1, 1, 9, 6)),
			(HourlyTask, datetime(2024, 1, 1, 9, 0), datetime(2024, 1, 1, 9, 1)),
			(DailyTask, datetime(2024, 1, 1, 9, 30), datetime(2024, 1, 1, 10, 30)),
			(WeekdayTask, datetime(2024, 1, 1, 18, 0), datetime(2024, 1, 6, 18, 0)),
			(MonthlyTask, datetime(2024, 2, 1, 0, 0), datetime(2024, 2, 2, 0, 0)),
			(YearlyTask, datetime(2024, 1, 1, 0, 0), datetime(2024, 2, 1, 0, 0)),
		):
			with self.subTest(task=task):
				self.assertTrue(task.cron.matches(matches))
				self.assertEqual(task.cron.matches(misses), task is SampleTask)
		with (
			patch("samples.sample.Worker") as worker_type,
			patch("samples.sample.ProcessPool") as pool_type,
		):
			main()
			pool_type.assert_called_once_with()
			self.assertIs(
				worker_type.call_args.args[0],
				pool_type.return_value,
			)
			inspector: Inspector = worker_type.call_args.kwargs["inspector"]
			self.assertIsInstance(inspector, Inspector)
			self.assertEqual(len(inspector.exts), 3)
			self.assertIsInstance(inspector.exts[0], Ping)
			self.assertIsInstance(inspector.exts[1], Metrics)
			self.assertIsInstance(inspector.exts[2], Status)
			worker = worker_type.return_value
			self.assertEqual(
				[call.args[0] for call in worker.register.call_args_list],
				[
					SampleTask,
					EveryFiveMinutesTask,
					HourlyTask,
					DailyTask,
					WeekdayTask,
					MonthlyTask,
					YearlyTask,
				],
			)
			worker.run.assert_called_once_with()
		return

	def test_thread_and_process_pools(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type):
				with pool_type(max=1) as pool:
					task_id: int = pool.submit(Task.execute, PoolJob)
					self.assertEqual(receive_result(pool, task_id), "result")
		return

	def test_process_task_result_stays_in_execution_environment(self) -> None:
		with ProcessPool(max=1) as pool:
			task_id: int = pool.submit(Worker.execute, NonSerializableResultJob)
			self.assertIsInstance(receive_result(pool, task_id), float)
		return

	def test_task_hooks_run_in_thread_and_process_pools(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type):
				with pool_type(max=1) as pool:
					task_id: int = pool.submit(Worker.execute, HookPoolJob)
					self.assertIsInstance(receive_result(pool, task_id), float)
		return

	def test_pool_hooks_run_once_and_cleanup_after_task_failure(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type), TemporaryDirectory() as directory:
				with pool_type(
					max=2,
					setups=WritePoolSetup(directory),
					cleanups=WritePoolCleanup(directory),
				) as pool:
					first: int = pool.submit(pool_identity)
					self.assertEqual(receive_result(pool, first), "ready")
					failed: int = pool.submit(fail_pool_task)
					with self.assertRaisesRegex(ValueError, "task failure"):
						receive_result(pool, failed)
					last: int = pool.submit(pool_identity)
					self.assertEqual(receive_result(pool, last), "ready")
				lifecycles: list[list[str]] = [
					path.read_text(encoding="utf-8").splitlines()
					for path in Path(directory).iterdir()
				]
				self.assertEqual(lifecycles, [
					[
						"setup",
						"cleanup",
					],
					[
						"setup",
						"cleanup",
					],
				])
		return

	def test_pool_setup_failure_skips_cleanup_and_fails_shutdown(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type), TemporaryDirectory() as directory:
				pool = pool_type(
					max=1,
					setups=WritePoolSetup(directory, fail=True),
					cleanups=WritePoolCleanup(directory),
				)
				pool.submit(pool_identity)
				message: Optional[tuple[Optional[int], bool, object]] = pool.receive(timeout=30)
				self.assertIsNotNone(message)
				self.assertIsNone(message[0])
				with self.assertRaisesRegex(RuntimeError, "pool setup failed"):
					raise message[2]
				with self.assertRaisesRegex(RuntimeError, "before all tasks completed"):
					pool.shutdown()
				traces: list[Path] = list(Path(directory).iterdir())
				self.assertEqual(len(traces), 1)
				self.assertEqual(
					traces[0].read_text(encoding="utf-8").splitlines(),
					["setup"],
				)
		return

	def test_pool_cleanup_failure_runs_remaining_cleanups(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type), TemporaryDirectory() as directory:
				pool = pool_type(
					max=1,
					setups=WritePoolSetup(directory),
					cleanups=(
						WritePoolCleanup(directory, fail=True),
						WritePoolCleanup(directory, label="last cleanup"),
					),
				)
				task_id: int = pool.submit(pool_identity)
				self.assertEqual(receive_result(pool, task_id), "ready")
				with self.assertRaisesRegex(RuntimeError, "pool cleanup failed"):
					pool.shutdown()
				traces: list[Path] = list(Path(directory).iterdir())
				self.assertEqual(len(traces), 1)
				self.assertEqual(
					traces[0].read_text(encoding="utf-8").splitlines(),
					[
						"setup",
						"cleanup",
						"last cleanup",
					],
				)
		return

	def test_shutdown_reports_unread_task_failure(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type):
				pool = pool_type(max=1)
				pool.submit(fail_pool_task)
				with self.assertRaisesRegex(ValueError, "task failure"):
					pool.shutdown()
		return

	def test_unused_pool_does_not_run_lifecycle_hooks(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type), TemporaryDirectory() as directory:
				pool = pool_type(
					max=1,
					setups=WritePoolSetup(directory),
					cleanups=WritePoolCleanup(directory),
				)
				pool.shutdown()
				self.assertEqual(list(Path(directory).iterdir()), [])
		return

	def test_worker_uses_and_shuts_down_both_pools(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type):
				clock: Clock = Clock()
				executor: CapturingExecutor = CapturingExecutor(pool_type(max=1))
				worker: Worker = Worker(executor)
				worker.stopped = PoolEvent(clock, executor)
				worker.register(PoolJob)
				with patch.object(worker_module, "time", clock):
					worker.run()
				self.assertEqual(len(executor.submissions), 1)
				self.assertTrue(executor.closed)
		return

	def test_worker_propagates_failures_from_both_pools(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type):
				clock: Clock = Clock()
				executor: CapturingExecutor = CapturingExecutor(pool_type(max=1))
				worker: Worker = Worker(executor)
				worker.stopped = PoolEvent(clock, executor)
				worker.register(FailedPoolJob)
				with patch.object(worker_module, "time", clock):
					with self.assertRaisesRegex(ValueError, "error hook: worker task failure"):
						worker.run()
				self.assertTrue(executor.closed)
		return
