from abc import (
	ABC,
	abstractmethod,
)
from _thread import LockType
from datetime import datetime
from inspect import signature
from logging import (
	Logger,
	getLogger,
)
from threading import (
	Event,
	Lock,
)
from time import time
from types import FrameType
from typing import (
	Optional,
	Sequence,
	Union,
)

from .Startup import startup
from .Executor import Executor
from .Extension import Extension
from .Inspector import Inspector
from .Task import Task

class WorkerSetup(ABC):
	"""
	Worker 실행 전에 자원을 준비하는 hook 계약이다.
	"""

	@abstractmethod
	def __call__(
		self,
		worker: "Worker",
	) -> None:
		raise NotImplementedError


class WorkerCleanup(ABC):
	"""
	Worker 실행이 끝난 뒤 자원을 정리하는 hook 계약이다.
	"""

	@abstractmethod
	def __call__(
		self,
		worker: "Worker",
	) -> None:
		raise NotImplementedError


class Worker:
	"""
	등록된 작업을 로컬 분 경계에 실행하고 제출된 작업을 정리한다.
	"""

	logger: Logger = getLogger("Worker")

	def __init__(
		self,
		executor: Executor,
		setups: Optional[Union[WorkerSetup, Sequence[WorkerSetup]]] = None,
		cleanups: Optional[Union[WorkerCleanup, Sequence[WorkerCleanup]]] = None,
		inspector: Optional[Inspector] = None,
	) -> None:
		self.executor: Executor = executor
		self.inspector: Optional[Inspector] = inspector
		if inspector is not None:
			# Inspector가 없을 때는 기존 사용자 Executor의 무인자 계약을 유지한다.
			signature(executor.shutdown).bind(observer=self.outcome)
		self.setups: tuple[WorkerSetup, ...]
		if setups is None:
			self.setups = ()
		elif isinstance(setups, Sequence):
			self.setups = tuple(setups)
		else:
			self.setups = (setups,)
		if not all(callable(setup) for setup in self.setups):
			raise TypeError("Worker hooks must be callable")
		self.cleanups: tuple[WorkerCleanup, ...]
		if cleanups is None:
			self.cleanups = ()
		elif isinstance(cleanups, Sequence):
			self.cleanups = tuple(cleanups)
		else:
			self.cleanups = (cleanups,)
		if not all(callable(cleanup) for cleanup in self.cleanups):
			raise TypeError("Worker hooks must be callable")
		self.tasks: list[type[Task]] = []
		self.stopped: Event = Event()
		self.stop_requested: bool = False
		self.running: Event = Event()
		self.lock: LockType = Lock()
		self.active: dict[int, type[Task]] = {}
		self.completed: dict[type[Task], float] = {}
		self.contexts: dict[int, tuple[tuple[Extension, object], ...]] = {}
		self.hook_failures: list[BaseException] = []
		return

	@staticmethod
	def execute(task_type: type[Task]) -> float:
		"""
		Task 실행과 생명주기가 끝난 시각을 반환한다.
		"""
		Task.execute(task_type)
		completed_at: float = time()
		return completed_at

	def register(
		self,
		task_type: type[Task],
	) -> None:
		"""
		일정이 선언된 Task 클래스를 한 번 등록한다.
		"""
		if not isinstance(task_type, type) or not issubclass(task_type, Task) or task_type is Task:
			raise ValueError("Task 하위 클래스를 등록해야 합니다")
		if task_type in self.tasks:
			raise ValueError("이미 등록된 Task입니다")
		self.tasks.append(task_type)
		return

	def stop(
		self,
		signum: Optional[int] = None,
		frame: Optional[FrameType] = None,
	) -> None:
		"""
		새 제출을 중단하고 실행 중인 작업이 끝나기를 요청한다.
		SIGINT 핸들러로 등록한 경우에도 같은 종료를 요청한다.
		"""
		if signum is not None:
			# 신호 핸들러에서는 재진입 가능한 잠금 작업을 피한다.
			self.stop_requested = True
			return
		with self.lock:
			self.running.clear()
			self.stopped.set()
		return

	def receive(self) -> None:
		if self.inspector is not None:
			self.inspector.check()
		while True:
			message: Optional[tuple[Optional[int], bool, object]] = self.executor.receive()
			if message is None:
				break
			self.outcome(message)
		return

	def outcome(
		self,
		message: tuple[Optional[int], bool, object],
	) -> None:
		"""
		일반 수신과 종료 중 결과를 같은 경로에서 처리하고 end를 한 번만 호출한다.
		"""
		task_id, success, result = message
		if not success:
			failure: BaseException = result if isinstance(result, BaseException) else TypeError(
				"Pool failure is not an exception"
			)
			try:
				if self.inspector is not None and task_id is not None:
					self.finish(task_id, False)
			except BaseException:
				self.logger.exception("Task 실패 처리 중 Inspector end hook이 실패했습니다")
			raise failure
		if task_id is None or not isinstance(result, (int, float)):
			raise RuntimeError("Invalid task completion")
		task_type: type[Task] = self.active[task_id]
		self.completed[task_type] = float(result)
		try:
			self.finish(task_id, True)
		except BaseException as error:
			self.hook_failures.append(error)
			raise
		return

	def finish(
		self,
		task_id: int,
		success: Optional[bool],
	) -> None:
		task_type: type[Task] = self.active.pop(task_id)
		if self.inspector is not None:
			contexts: tuple[tuple[Extension, object], ...] = self.contexts.pop(task_id)
			self.inspector.end(
				f"{task_type.__module__}.{task_type.__qualname__}",
				contexts,
				success,
			)
		return

	def submit(
		self,
		task_type: type[Task],
	) -> None:
		contexts: tuple[tuple[Extension, object], ...] = ()
		name: str = f"{task_type.__module__}.{task_type.__qualname__}"
		if self.inspector is not None:
			contexts = self.inspector.begin(name)
		try:
			with self.lock:
				if self.stopped.is_set() or self.stop_requested:
					task_id: Optional[int] = None
				else:
					task_id = self.executor.submit(
						Worker.execute,
						task_type,
					)
					self.active[task_id] = task_type
					if self.inspector is not None:
						self.contexts[task_id] = contexts
		except BaseException:
			if self.inspector is not None:
				try:
					self.inspector.end(name, contexts, None)
				except BaseException:
					self.logger.exception("Task 제출 실패 처리 중 Inspector end hook이 실패했습니다")
			raise
		if task_id is None and self.inspector is not None:
			self.inspector.end(name, contexts, None)
		return

	def run(self) -> None:
		"""
		현재 분을 제외하고 이후 발생을 감시하며 실패를 호출자에게 전파한다.
		"""
		last_minute: int = int(time() // 60)
		failure: Optional[BaseException] = None
		try:
			startup(self)
			for setup in self.setups:
				setup(self)
			if self.inspector is not None:
				self.inspector.start(self)
			with self.lock:
				if not self.stopped.is_set() and not self.stop_requested:
					self.running.set()
			while not self.stopped.is_set() and not self.stop_requested:
				now: float = time()
				minute: int = int(now // 60)
				busy_at_boundary: set[type[Task]] = set()
				self.receive()
				for task_type, completed_at in list(self.completed.items()):
					if completed_at < (minute + 1) * 60:
						if minute > last_minute and completed_at >= minute * 60:
							busy_at_boundary.add(task_type)
						del self.completed[task_type]
				if minute > last_minute:
					last_minute = minute
					local_time: datetime = datetime.fromtimestamp(minute * 60)
					for task_type in self.tasks:
						if (
							task_type not in self.active.values()
							and (
								task_type not in self.completed
								or self.completed[task_type] < minute * 60
							)
							and task_type not in busy_at_boundary
							and task_type.cron.matches(local_time)
						):
							if self.stopped.is_set() or self.stop_requested:
								break
							self.receive()
							self.submit(task_type)
				delay: float = min(0.1, max(0.01, (minute + 1) * 60 - time()))
				self.stopped.wait(delay)
		except BaseException as error:
			failure = error
		finally:
			self.stop()
			try:
				if self.inspector is None:
					self.executor.shutdown()
				else:
					self.executor.shutdown(observer=self.outcome)
			except BaseException as error:
				if failure is None:
					failure = error
				elif (
					any(failure is hook_error for hook_error in self.hook_failures)
					and not any(error is hook_error for hook_error in self.hook_failures)
				):
					self.logger.error("Task 완료 hook 실패 후 Executor 종료가 실패했습니다", exc_info=failure)
					failure = error
				elif self.inspector is not None:
					self.logger.exception("Worker 종료 중 Executor 정리가 실패했습니다")
			if self.inspector is not None:
				# 알림이 유실된 작업도 성공으로 간주하지 않고 한 번 종료한다.
				if self.active and failure is None:
					failure = RuntimeError("Worker stopped before all task outcomes were received")
				for task_id in list(self.active):
					try:
						self.finish(task_id, None)
					except BaseException as error:
						if failure is None:
							failure = error
			inspector_failure: Optional[BaseException] = None
			if self.inspector is not None:
				try:
					self.inspector.stop()
				except BaseException as error:
					inspector_failure = error
					if failure is not None:
						self.logger.exception("Worker 종료 중 Inspector 정리가 실패했습니다")
			cleanup_failure: Optional[BaseException] = None
			for cleanup in self.cleanups:
				try:
					cleanup(self)
				except BaseException as error:
					if cleanup_failure is not None:
						error.__context__ = cleanup_failure
					cleanup_failure = error
			if failure is None:
				failure = cleanup_failure
			if failure is None:
				failure = inspector_failure
		if failure is not None:
			raise failure
		return
