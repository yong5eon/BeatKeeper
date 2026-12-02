import unittest
from contextlib import redirect_stdout
from datetime import datetime
from importlib import import_module
from io import StringIO
from os import environ
from threading import Event
from types import ModuleType
from typing import Optional
from unittest.mock import patch

from BeatKeeper import (
	PoolCleanup,
	PoolSetup,
	Properties,
	ProcessPool,
	Task,
	TaskComplete,
	TaskSetup,
	ThreadPool,
	Worker,
	WorkerCleanup,
	WorkerSetup,
)
from BeatKeeper.Startup import LOGO
from samples.sample import WeekdayTask


worker_module: ModuleType = import_module("BeatKeeper.Worker")


class Prepare(TaskSetup):
	def __call__(self, task: Task) -> None:
		return


class Finish(TaskComplete):
	def __call__(
		self,
		task: Task,
		result: object,
	) -> None:
		return


class PreparePool(PoolSetup):
	def __call__(self) -> None:
		return


class CleanPool(PoolCleanup):
	def __call__(self) -> None:
		return


class HookJob(
	Task,
	properties=Properties(),
	setups=Prepare(),
	completes=Finish(),
):
	def run(self) -> None:
		return


class TtyOutput(StringIO):
	def isatty(self) -> bool:
		return True


class BrokenOutput(StringIO):
	def write(self, text: str) -> int:
		raise OSError("stdout failed")


class First(
	Task,
	properties=Properties(),
):
	def run(self) -> None:
		return


class Second(
	Task,
	properties=Properties(),
):
	def run(self) -> None:
		return


class GapJob(
	Task,
	properties=Properties(
		minute="30",
		hour="2",
	),
):
	def run(self) -> None:
		return


class AfterGapJob(
	Task,
	properties=Properties(
		minute="0",
		hour="3",
	),
):
	def run(self) -> None:
		return


class FoldJob(
	Task,
	properties=Properties(
		minute="30",
		hour="1",
	),
):
	def run(self) -> None:
		return


class Clock:
	def __init__(self) -> None:
		self.now: float = 0
		return

	def __call__(self) -> float:
		return self.now


class FakeJob:
	def __init__(self) -> None:
		self.value: Optional[tuple[object, float]] = None
		self.error: Optional[Exception] = None
		self.delivered: bool = False
		self.waited: bool = False
		return

	def done(self) -> bool:
		return self.value is not None or self.error is not None

	def set_result(self, result: tuple[object, float]) -> None:
		self.value = result
		return

	def set_exception(self, error: Exception) -> None:
		self.error = error
		return


class FakeExecutor:
	def __init__(
		self,
		clock: Optional[Clock] = None,
	) -> None:
		self.clock: Optional[Clock] = clock
		self.jobs: list[FakeJob] = []
		self.submissions: list[tuple[float, object]] = []
		self.closed: bool = False
		return

	def submit(
		self,
		fn: object,
		*args: object,
		**kwargs: object,
	) -> int:
		job: FakeJob = FakeJob()
		self.jobs.append(job)
		if self.clock is not None:
			self.submissions.append((self.clock.now, args[0]))
		return len(self.jobs) - 1

	def receive(self) -> Optional[tuple[Optional[int], bool, object]]:
		for index, job in enumerate(self.jobs):
			if job.done() and not job.delivered:
				job.delivered = True
				if job.error is not None:
					return index, False, job.error
				if job.value is not None:
					return index, True, float(job.value[1])
		return None

	def shutdown(
		self,
	) -> None:
		self.closed = True
		return


class RecordingExecutor(FakeExecutor):
	def __init__(
		self,
		events: list[str],
		clock: Optional[Clock] = None,
		shutdown_error: Optional[BaseException] = None,
	) -> None:
		super().__init__(clock)
		self.events: list[str] = events
		self.shutdown_error: Optional[BaseException] = shutdown_error
		return

	def submit(
		self,
		fn: object,
		*args: object,
		**kwargs: object,
	) -> int:
		self.events.append("submit")
		return super().submit(
			fn,
			*args,
			**kwargs,
		)

	def shutdown(
		self,
	) -> None:
		self.events.append("shutdown")
		self.closed = True
		if self.shutdown_error is not None:
			raise self.shutdown_error
		return


class RecordStartup:
	def __init__(
		self,
		events: list[str],
	) -> None:
		self.events: list[str] = events
		return

	def __call__(
		self,
		worker: Worker,
	) -> None:
		self.events.append("startup")
		return


class RecordWorkerSetup(WorkerSetup):
	def __init__(
		self,
		events: list[str],
		name: str,
		error: Optional[BaseException] = None,
	) -> None:
		self.events: list[str] = events
		self.name: str = name
		self.error: Optional[BaseException] = error
		self.workers: list[Worker] = []
		return

	def __call__(
		self,
		worker: Worker,
	) -> None:
		self.events.append(self.name)
		self.workers.append(worker)
		if self.error is not None:
			raise self.error
		return


class RecordWorkerCleanup(WorkerCleanup):
	def __init__(
		self,
		events: list[str],
		name: str,
		error: Optional[BaseException] = None,
	) -> None:
		self.events: list[str] = events
		self.name: str = name
		self.error: Optional[BaseException] = error
		self.workers: list[Worker] = []
		return

	def __call__(
		self,
		worker: Worker,
	) -> None:
		self.events.append(self.name)
		self.workers.append(worker)
		if self.error is not None:
			raise self.error
		return


class DeferredExecutor(FakeExecutor):
	def __init__(self) -> None:
		super().__init__()
		self.deferred: list[FakeJob] = []
		return

	def submit(
		self,
		fn: object,
		*args: object,
		**kwargs: object,
	) -> int:
		job: FakeJob = FakeJob()
		self.jobs.append(job)
		self.deferred.append(job)
		return len(self.jobs) - 1

	def shutdown(self) -> None:
		for job in self.deferred:
			job.waited = True
			if not job.done():
				job.set_result((None, 0))
		super().shutdown()
		return


class ScriptedEvent(Event):
	def __init__(
		self,
		clock: Clock,
		executor: FakeExecutor,
		fail: bool = False,
		stagger: bool = False,
	) -> None:
		super().__init__()
		self.clock: Clock = clock
		self.executor: FakeExecutor = executor
		self.fail: bool = fail
		self.stagger: bool = stagger
		self.ticks: int = 0
		return

	def wait(
		self,
		timeout: Optional[float] = None,
	) -> bool:
		self.ticks += 1
		if self.fail and self.ticks == 2:
			self.executor.jobs[0].set_exception(RuntimeError("failure"))
			self.executor.jobs[1].set_result((None, self.clock.now))
		elif self.stagger and self.ticks == 2:
			self.executor.jobs[1].set_result((None, self.clock.now - 1))
		elif not self.fail and self.ticks in (3, 4):
			for job in self.executor.jobs:
				if not job.done():
					job.set_result((None, self.clock.now - 1))
			if self.ticks == 4:
				self.set()
		self.clock.now += 60
		return self.is_set()


class FoldDateTime:
	@classmethod
	def fromtimestamp(
		cls,
		timestamp: float,
	) -> datetime:
		if timestamp in (60, 3660):
			return datetime(2024, 11, 3, 1, 30)
		return datetime(2024, 11, 3, 1, 31)


class GapDateTime:
	@classmethod
	def fromtimestamp(
		cls,
		timestamp: float,
	) -> datetime:
		if timestamp == 60:
			return datetime(2024, 3, 10, 1, 59)
		return datetime(2024, 3, 10, 3, int(timestamp // 60) - 2)


class FoldEvent(Event):
	def __init__(
		self,
		clock: Clock,
		executor: FakeExecutor,
		busy: bool = False,
	) -> None:
		super().__init__()
		self.clock: Clock = clock
		self.executor: FakeExecutor = executor
		self.busy: bool = busy
		self.ticks: int = 0
		return

	def wait(
		self,
		timeout: Optional[float] = None,
	) -> bool:
		self.ticks += 1
		if self.ticks == 1:
			self.clock.now = 60
		elif self.ticks == 2:
			if not self.busy:
				self.executor.jobs[0].set_result((None, 60))
			self.clock.now = 3660
		else:
			index: int = 0 if self.busy else 1
			self.executor.jobs[index].set_result((None, 3660))
			self.set()
		return self.is_set()


class StopAfterOccurrenceEvent(Event):
	def __init__(self, clock: Clock) -> None:
		super().__init__()
		self.clock: Clock = clock
		self.ticks: int = 0
		return

	def wait(
		self,
		timeout: Optional[float] = None,
	) -> bool:
		self.ticks += 1
		if self.ticks == 1:
			self.clock.now = 60
		else:
			self.set()
		return self.is_set()


class BoundaryEvent(Event):
	def __init__(
		self,
		clock: Clock,
		executor: FakeExecutor,
		skip: bool = False,
	) -> None:
		super().__init__()
		self.clock: Clock = clock
		self.executor: FakeExecutor = executor
		self.skip: bool = skip
		self.ticks: int = 0
		return

	def wait(
		self,
		timeout: Optional[float] = None,
	) -> bool:
		self.ticks += 1
		if self.ticks == 1:
			self.clock.now = 60
		elif self.ticks == 2:
			if self.skip:
				self.executor.jobs[0].set_result((None, 61))
				self.clock.now = 240
			else:
				self.executor.jobs[0].set_result((None, 121))
				self.clock.now = 122
		elif self.ticks == 3 and not self.skip:
			self.clock.now = 180
		else:
			for job in self.executor.jobs:
				if not job.done():
					job.set_result((None, self.clock.now))
			self.set()
		return self.is_set()


class WorkerTests(unittest.TestCase):
	def test_worker_hooks_run_in_order_around_scheduling(self) -> None:
		events: list[str] = []
		clock: Clock = Clock()
		executor: RecordingExecutor = RecordingExecutor(events, clock)
		first_setup: RecordWorkerSetup = RecordWorkerSetup(events, "setup first")
		last_setup: RecordWorkerSetup = RecordWorkerSetup(events, "setup last")
		first_cleanup: RecordWorkerCleanup = RecordWorkerCleanup(events, "cleanup first")
		last_cleanup: RecordWorkerCleanup = RecordWorkerCleanup(events, "cleanup last")
		worker: Worker = Worker(
			executor,
			setups=(
				first_setup,
				last_setup,
			),
			cleanups=(
				first_cleanup,
				last_cleanup,
			),
		)
		worker.stopped = StopAfterOccurrenceEvent(clock)
		worker.register(First)
		with patch.object(worker_module, "time", clock):
			with patch.object(worker_module, "startup", RecordStartup(events)):
				worker.run()
		self.assertEqual(events, [
			"startup",
			"setup first",
			"setup last",
			"submit",
			"shutdown",
			"cleanup first",
			"cleanup last",
		])
		self.assertEqual(first_setup.workers, [worker])
		self.assertEqual(last_setup.workers, [worker])
		self.assertEqual(first_cleanup.workers, [worker])
		self.assertEqual(last_cleanup.workers, [worker])
		return

	def test_worker_hooks_accept_single_instances(self) -> None:
		events: list[str] = []
		executor: RecordingExecutor = RecordingExecutor(events)
		setup: RecordWorkerSetup = RecordWorkerSetup(events, "setup")
		cleanup: RecordWorkerCleanup = RecordWorkerCleanup(events, "cleanup")
		worker: Worker = Worker(
			executor,
			setups=setup,
			cleanups=cleanup,
		)
		worker.stop()
		with patch.object(worker_module, "startup", RecordStartup(events)):
			worker.run()
		self.assertEqual(events, [
			"startup",
			"setup",
			"shutdown",
			"cleanup",
		])
		self.assertEqual(setup.workers, [worker])
		self.assertEqual(cleanup.workers, [worker])
		return

	def test_setup_failure_stops_setups_and_runs_cleanup(self) -> None:
		events: list[str] = []
		setup_error: RuntimeError = RuntimeError("setup failure")
		executor: RecordingExecutor = RecordingExecutor(
			events,
			shutdown_error=RuntimeError("shutdown failure"),
		)
		failed_setup: RecordWorkerSetup = RecordWorkerSetup(
			events,
			"setup failure",
			setup_error,
		)
		later_setup: RecordWorkerSetup = RecordWorkerSetup(events, "later setup")
		first_cleanup: RecordWorkerCleanup = RecordWorkerCleanup(
			events,
			"cleanup first",
			RuntimeError("cleanup failure"),
		)
		last_cleanup: RecordWorkerCleanup = RecordWorkerCleanup(events, "cleanup last")
		worker: Worker = Worker(
			executor,
			setups=(
				failed_setup,
				later_setup,
			),
			cleanups=(
				first_cleanup,
				last_cleanup,
			),
		)
		with patch.object(worker_module, "startup", RecordStartup(events)):
			with self.assertRaises(RuntimeError) as raised:
				worker.run()
		self.assertIs(raised.exception, setup_error)
		self.assertEqual(events, [
			"startup",
			"setup failure",
			"shutdown",
			"cleanup first",
			"cleanup last",
		])
		self.assertEqual(later_setup.workers, [])
		self.assertTrue(executor.closed)
		return

	def test_worker_failure_has_priority_over_shutdown_and_cleanup(self) -> None:
		events: list[str] = []
		executor: RecordingExecutor = RecordingExecutor(
			events,
			shutdown_error=RuntimeError("shutdown failure"),
		)
		setup: RecordWorkerSetup = RecordWorkerSetup(events, "setup")
		first_cleanup: RecordWorkerCleanup = RecordWorkerCleanup(
			events,
			"cleanup first",
			RuntimeError("cleanup failure"),
		)
		last_cleanup: RecordWorkerCleanup = RecordWorkerCleanup(events, "cleanup last")
		worker: Worker = Worker(
			executor,
			setups=setup,
			cleanups=(
				first_cleanup,
				last_cleanup,
			),
		)
		worker_error: RuntimeError = RuntimeError("worker failure")
		with patch.object(worker_module, "startup", RecordStartup(events)):
			with patch.object(executor, "receive", side_effect=worker_error):
				with self.assertRaises(RuntimeError) as raised:
					worker.run()
		self.assertIs(raised.exception, worker_error)
		self.assertEqual(events, [
			"startup",
			"setup",
			"shutdown",
			"cleanup first",
			"cleanup last",
		])
		self.assertTrue(executor.closed)
		return

	def test_shutdown_failure_has_priority_over_cleanup(self) -> None:
		events: list[str] = []
		shutdown_error: RuntimeError = RuntimeError("shutdown failure")
		executor: RecordingExecutor = RecordingExecutor(
			events,
			shutdown_error=shutdown_error,
		)
		cleanup: RecordWorkerCleanup = RecordWorkerCleanup(
			events,
			"cleanup",
			RuntimeError("cleanup failure"),
		)
		worker: Worker = Worker(
			executor,
			cleanups=cleanup,
		)
		worker.stop()
		with patch.object(worker_module, "startup", RecordStartup(events)):
			with self.assertRaises(RuntimeError) as raised:
				worker.run()
		self.assertIs(raised.exception, shutdown_error)
		self.assertEqual(events, [
			"startup",
			"shutdown",
			"cleanup",
		])
		self.assertTrue(executor.closed)
		return

	def test_cleanup_failure_runs_remaining_hooks_and_propagates_last(self) -> None:
		events: list[str] = []
		executor: RecordingExecutor = RecordingExecutor(events)
		first_error: RuntimeError = RuntimeError("first cleanup failure")
		last_error: RuntimeError = RuntimeError("last cleanup failure")
		first_cleanup: RecordWorkerCleanup = RecordWorkerCleanup(
			events,
			"cleanup first",
			first_error,
		)
		last_cleanup: RecordWorkerCleanup = RecordWorkerCleanup(
			events,
			"cleanup last",
			last_error,
		)
		final_cleanup: RecordWorkerCleanup = RecordWorkerCleanup(events, "cleanup final")
		worker: Worker = Worker(
			executor,
			cleanups=(
				first_cleanup,
				last_cleanup,
				final_cleanup,
			),
		)
		worker.stop()
		with patch.object(worker_module, "startup", RecordStartup(events)):
			with self.assertRaises(RuntimeError) as raised:
				worker.run()
		self.assertIs(raised.exception, last_error)
		self.assertIs(last_error.__context__, first_error)
		self.assertEqual(events, [
			"startup",
			"shutdown",
			"cleanup first",
			"cleanup last",
			"cleanup final",
		])
		return

	def test_startup_lists_pool_tasks_schedules_and_hooks(self) -> None:
		for pool_type in (
			ThreadPool,
			ProcessPool,
		):
			with self.subTest(pool=pool_type):
				worker: Worker = Worker(pool_type(
					max=3,
					setups=PreparePool(),
					cleanups=CleanPool(),
				))
				worker.register(HookJob)
				worker.register(WeekdayTask)
				worker.stop()
				output: StringIO = StringIO()
				with redirect_stdout(output):
					worker.run()
				text: str = output.getvalue()
				self.assertTrue(text.startswith(LOGO + "\n\nStarting Worker\n"))
				self.assertIn(f"Pool: {pool_type.__name__} (concurrency=3)", text)
				if pool_type is ProcessPool:
					self.assertIn("setups: IgnoreInterrupt, PreparePool", text)
				else:
					self.assertIn("setups: PreparePool", text)
				self.assertIn("cleanups: CleanPool", text)
				self.assertIn("Tasks: 2 tasks", text)
				self.assertIn("- HookJob", text)
				self.assertIn("setups: Prepare", text)
				self.assertIn("completes: Finish", text)
				self.assertIn("- WeekdayTask", text)
				self.assertIn("minute='0' hour='18' day='*' month='*' weekday='MON-FRI'", text)
				self.assertNotIn("\033[", text)
		return

	def test_startup_supports_generic_executor_and_terminal_color(self) -> None:
		for no_color in (
			"",
			"1",
		):
			with self.subTest(no_color=no_color):
				executor: FakeExecutor = FakeExecutor()
				worker: Worker = Worker(executor)
				worker.stop()
				output: TtyOutput = TtyOutput()
				with patch.dict(environ, {"NO_COLOR": no_color}):
					with redirect_stdout(output):
						worker.run()
				text: str = output.getvalue()
				self.assertIn("Executor: FakeExecutor", text)
				self.assertIn("Tasks: 0 tasks", text)
				self.assertTrue(text.startswith("\n\033[38;5;39m" if not no_color else LOGO))
				self.assertEqual(text.count("\033[38;5;"), 7 if not no_color else 0)
				if not no_color:
					for line in LOGO.splitlines()[1:8]:
						self.assertIn(f"{line}\033[0m\n", text)
				self.assertIn('\n"Keep your tasks in rhythm."\n', text)
				self.assertEqual("\033[1;38;5;51mStarting Worker\033[0m" in text, not no_color)
				self.assertTrue(executor.closed)
		return

	def test_startup_failure_still_shuts_down_executor(self) -> None:
		executor: FakeExecutor = FakeExecutor()
		worker: Worker = Worker(executor)
		with redirect_stdout(BrokenOutput()):
			with self.assertRaisesRegex(OSError, "stdout failed"):
				worker.run()
		self.assertTrue(executor.closed)
		return

	def test_skip_overlap_stop_and_drain(self) -> None:
		clock: Clock = Clock()
		executor: FakeExecutor = FakeExecutor(clock)
		worker: Worker = Worker(executor)
		worker.stopped = ScriptedEvent(clock, executor, stagger=True)
		worker.register(First)
		worker.register(Second)
		with patch.object(worker_module, "time", clock):
			worker.run()
		self.assertEqual(executor.submissions, [
			(60, First),
			(60, Second),
			(120, Second),
			(180, First),
			(180, Second),
		])
		self.assertTrue(executor.closed)
		self.assertTrue(all(job.done() for job in executor.jobs))
		return

	def test_failure_stops_and_drains(self) -> None:
		clock: Clock = Clock()
		executor: FakeExecutor = FakeExecutor()
		worker: Worker = Worker(executor)
		worker.stopped = ScriptedEvent(clock, executor, fail=True)
		worker.register(First)
		worker.register(Second)
		with patch.object(worker_module, "time", clock):
			with self.assertRaisesRegex(RuntimeError, "failure"):
				worker.run()
		self.assertEqual(len(executor.jobs), 2)
		self.assertTrue(executor.closed)
		return

	def test_stop_waits_for_submitted_run(self) -> None:
		clock: Clock = Clock()
		executor: DeferredExecutor = DeferredExecutor()
		worker: Worker = Worker(executor)
		worker.stopped = StopAfterOccurrenceEvent(clock)
		worker.register(First)
		with patch.object(worker_module, "time", clock):
			worker.run()
		self.assertTrue(executor.deferred[0].waited)
		self.assertTrue(executor.deferred[0].done())
		self.assertTrue(executor.closed)
		return

	def test_fold_runs_twice(self) -> None:
		clock: Clock = Clock()
		executor: FakeExecutor = FakeExecutor(clock)
		worker: Worker = Worker(executor)
		worker.stopped = FoldEvent(clock, executor)
		worker.register(FoldJob)
		with patch.object(worker_module, "time", clock):
			with patch.object(worker_module, "datetime", FoldDateTime):
				worker.run()
		self.assertEqual(executor.submissions, [
			(60, FoldJob),
			(3660, FoldJob),
		])
		return

	def test_fold_skips_second_occurrence_while_busy(self) -> None:
		clock: Clock = Clock()
		executor: FakeExecutor = FakeExecutor(clock)
		worker: Worker = Worker(executor)
		worker.stopped = FoldEvent(clock, executor, busy=True)
		worker.register(FoldJob)
		with patch.object(worker_module, "time", clock):
			with patch.object(worker_module, "datetime", FoldDateTime):
				worker.run()
		self.assertEqual(executor.submissions, [(60, FoldJob)])
		return

	def test_gap_does_not_run_missing_wall_time(self) -> None:
		clock: Clock = Clock()
		executor: FakeExecutor = FakeExecutor(clock)
		worker: Worker = Worker(executor)
		worker.stopped = ScriptedEvent(clock, executor)
		worker.register(GapJob)
		worker.register(AfterGapJob)
		with patch.object(worker_module, "time", clock):
			with patch.object(worker_module, "datetime", GapDateTime):
				worker.run()
		self.assertEqual(executor.submissions, [(120, AfterGapJob)])
		return

	def test_completion_after_boundary_skips_occurrence(self) -> None:
		clock: Clock = Clock()
		executor: FakeExecutor = FakeExecutor(clock)
		worker: Worker = Worker(executor)
		worker.stopped = BoundaryEvent(clock, executor)
		worker.register(First)
		with patch.object(worker_module, "time", clock):
			worker.run()
		self.assertEqual(executor.submissions, [
			(60, First),
			(180, First),
		])
		return

	def test_completion_received_before_submission_uses_boundary(self) -> None:
		for completed_at in (
			59.9,
			60.0,
			60.1,
		):
			with self.subTest(completed_at=completed_at):
				clock: Clock = Clock()
				executor: FakeExecutor = FakeExecutor(clock)
				worker: Worker = Worker(executor)
				worker.stopped = StopAfterOccurrenceEvent(clock)
				worker.active[99] = Second
				worker.register(First)
				worker.register(Second)
				with patch.object(worker_module, "time", clock):
					with patch.object(
						executor,
						"receive",
						side_effect=[
							None,
							None,
							(
								99,
								True,
								completed_at,
							),
							None,
							None,
						],
					):
						worker.run()
				if completed_at == 59.9:
					self.assertEqual(executor.submissions, [
						(
							60,
							First,
						),
						(
							60,
							Second,
						),
					])
				else:
					self.assertEqual(executor.submissions, [
						(
							60,
							First,
						),
					])
				self.assertTrue(executor.closed)
		return

	def test_missed_minutes_are_not_replayed(self) -> None:
		clock: Clock = Clock()
		executor: FakeExecutor = FakeExecutor(clock)
		worker: Worker = Worker(executor)
		worker.stopped = BoundaryEvent(clock, executor, skip=True)
		worker.register(First)
		with patch.object(worker_module, "time", clock):
			worker.run()
		self.assertEqual(executor.submissions, [
			(60, First),
			(240, First),
		])
		return

	def test_registration(self) -> None:
		executor: FakeExecutor = FakeExecutor()
		worker: Worker = Worker(executor)
		worker.register(First)
		with self.assertRaises(ValueError):
			worker.register(First)
		with self.assertRaises(ValueError):
			worker.register(Task)
		executor.shutdown()
		return
