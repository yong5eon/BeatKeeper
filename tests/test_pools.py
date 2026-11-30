import unittest
from concurrent.futures import (
	Executor,
	Future,
)
from datetime import datetime
from importlib import import_module
from os import getpid
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import (
	Event,
	get_ident,
)
from types import ModuleType
from typing import Optional
from unittest.mock import patch

from BeatKeeper import (
	Properties,
	Task,
	TaskComplete,
	TaskSetup,
	Pool,
	PoolCleanup,
	PoolSetup,
	ProcessPool,
	ThreadPool,
	Worker,
)
from BeatKeeper.Task import execute_task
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


def fail_pool_task() -> str:
	raise ValueError("task failure")


class Clock:
	def __init__(self) -> None:
		self.now: float = 0
		return

	def __call__(self) -> float:
		return self.now


class CapturingExecutor(Executor):
	def __init__(
		self,
		executor: Executor,
	) -> None:
		self.executor: Executor = executor
		self.futures: list[Future[object]] = []
		self.closed: bool = False
		return

	def submit(
		self,
		fn: object,
		*args: object,
		**kwargs: object,
	) -> Future[object]:
		future: Future[object] = self.executor.submit(fn, *args, **kwargs)
		self.futures.append(future)
		return future

	def shutdown(
		self,
		wait: bool = True,
		*,
		cancel_futures: bool = False,
	) -> None:
		self.executor.shutdown(wait=wait, cancel_futures=cancel_futures)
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
		if not self.executor.futures:
			self.clock.now = 60
		else:
			self.executor.futures[0].result(timeout=30)
			self.set()
		return self.is_set()


class PoolTests(unittest.TestCase):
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
					future: Future[object] = pool.submit(execute_task, task)
					self.assertEqual(future.result(timeout=30), expected)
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
		with patch("samples.sample.Worker") as worker_type, patch("samples.sample.ProcessPool"):
			main()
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
					future: Future[object] = pool.submit(execute_task, PoolJob)
					self.assertEqual(future.result(timeout=30), "result")
		return

	def test_task_hooks_run_in_thread_and_process_pools(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type):
				with pool_type(max=1) as pool:
					future: Future[object] = pool.submit(execute_task, HookPoolJob)
					self.assertEqual(future.result(timeout=30), "hook result")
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
					first: Future[object] = pool.submit(pool_identity)
					self.assertEqual(first.result(timeout=30), "ready")
					failed: Future[object] = pool.submit(fail_pool_task)
					with self.assertRaisesRegex(ValueError, "task failure"):
						failed.result(timeout=30)
					last: Future[object] = pool.submit(pool_identity)
					self.assertEqual(last.result(timeout=30), "ready")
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
				future: Future[object] = pool.submit(pool_identity)
				with self.assertRaisesRegex(RuntimeError, "pool setup failed"):
					future.result(timeout=30)
				with self.assertRaisesRegex(RuntimeError, "execution environment failed"):
					pool.shutdown(wait=True)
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
				future: Future[object] = pool.submit(pool_identity)
				self.assertEqual(future.result(timeout=30), "ready")
				with self.assertRaisesRegex(RuntimeError, "execution environment failed"):
					pool.shutdown(wait=True)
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
				self.assertEqual(len(executor.futures), 1)
				self.assertTrue(executor.closed)
		return
