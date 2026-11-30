import unittest

from BeatKeeper import (
	Properties,
	Task,
	TaskComplete,
	TaskError,
	TaskSetup,
)
from BeatKeeper.Task import execute_task


class RecordSetup(TaskSetup):
	def __init__(self, label: str) -> None:
		self.label: str = label
		return

	def __call__(self, task: Task) -> None:
		if not isinstance(task, LifecycleJob):
			raise TypeError("setup callback에 Task 인스턴스가 전달되어야 합니다")
		LifecycleJob.events.append(self.label)
		if task.failure == "setup":
			raise RuntimeError("setup")
		return


class RecordComplete(TaskComplete):
	def __init__(self, label: str) -> None:
		self.label: str = label
		return

	def __call__(
		self,
		task: Task,
		result: object,
	) -> None:
		if not isinstance(task, LifecycleJob) or result != "result":
			raise TypeError("complete callback 인자가 올바르지 않습니다")
		LifecycleJob.events.append(self.label)
		if task.failure == "complete":
			raise RuntimeError("complete")
		return


class RecordError(TaskError):
	def __call__(
		self,
		task: Task,
		error: Exception,
	) -> None:
		if not isinstance(task, LifecycleJob) or str(error) != task.failure:
			raise TypeError("error callback 인자가 올바르지 않습니다")
		LifecycleJob.events.append("error hook")
		return


class LifecycleJob(
	Task,
	properties=Properties(),
	setups=(
		RecordSetup("setup hook 1"),
		RecordSetup("setup hook 2"),
	),
	completes=(
		RecordComplete("complete hook 1"),
		RecordComplete("complete hook 2"),
	),
	errors=RecordError(),
):
	events: list[str] = []
	failure: str = ""

	def run(self) -> str:
		self.events.append("run")
		if self.failure == "run":
			raise RuntimeError("run")
		return "result"


class TaskTests(unittest.TestCase):
	def test_properties_validation_and_forwarding(self) -> None:
		class Parent:
			def __init_subclass__(
				cls,
				*,
				marker: str,
				**kwargs: object,
			) -> None:
				super().__init_subclass__(**kwargs)
				cls.marker = marker
				return

		class Job(
			Task,
			Parent,
			properties=Properties(minute="*"),
			marker="forwarded",
		):
			def run(self) -> None:
				return

		self.assertEqual(Job.marker, "forwarded")

		class HookParent(
			Task,
			properties=Properties(),
			setups=RecordSetup("inherited setup"),
			completes=RecordComplete("inherited complete"),
		):
			def run(self) -> None:
				return

		class InheritedHooks(
			HookParent,
			properties=Properties(),
		):
			pass

		class ResetHooks(
			HookParent,
			properties=Properties(),
			setups=(),
			completes=(),
		):
			pass

		self.assertEqual(InheritedHooks.setups, HookParent.setups)
		self.assertEqual(InheritedHooks.completes, HookParent.completes)
		self.assertEqual(ResetHooks.setups, ())
		self.assertEqual(ResetHooks.completes, ())
		with self.assertRaises(ValueError):
			class Invalid(
				Task,
				properties=Properties(minute="bad"),
			):
				def run(self) -> None:
					return
		with self.assertRaises(TypeError):
			class InvalidProperties(
				Task,
				properties="* * * * *",
			):
				def run(self) -> None:
					return
		with self.assertRaises(TypeError):
			class InvalidHooks(
				Task,
				properties=Properties(),
				setups=(object(),),
			):
				def run(self) -> None:
					return
		with self.assertRaises(TypeError):
			Properties(minute=5)
		return

	def test_lifecycle_and_failures(self) -> None:
		self.assertFalse(hasattr(Task, "setup"))
		self.assertFalse(hasattr(Task, "complete"))
		LifecycleJob.events.clear()
		LifecycleJob.failure = ""
		self.assertEqual(execute_task(LifecycleJob), "result")
		self.assertEqual(LifecycleJob.events, [
			"setup hook 1",
			"setup hook 2",
			"run",
			"complete hook 1",
			"complete hook 2",
		])
		for failure, expected in (
			(
				"setup",
				[
					"setup hook 1",
					"error hook",
				],
			),
			(
				"run",
				[
					"setup hook 1",
					"setup hook 2",
					"run",
					"error hook",
				],
			),
			(
				"complete",
				[
					"setup hook 1",
					"setup hook 2",
					"run",
					"complete hook 1",
					"error hook",
				],
			),
		):
			LifecycleJob.events.clear()
			LifecycleJob.failure = failure
			with self.assertRaisesRegex(RuntimeError, failure):
				execute_task(LifecycleJob)
			self.assertEqual(LifecycleJob.events, expected)
		return
