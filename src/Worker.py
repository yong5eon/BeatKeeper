from abc import (
	ABC,
	abstractmethod,
)
from _thread import LockType
from datetime import datetime
from threading import (
	Event,
	Lock,
)
from time import time
from typing import (
	Optional,
	Sequence,
	Union,
)

from .Startup import startup
from .Executor import Executor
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

	def __init__(
		self,
		executor: Executor,
		setups: Optional[Union[WorkerSetup, Sequence[WorkerSetup]]] = None,
		cleanups: Optional[Union[WorkerCleanup, Sequence[WorkerCleanup]]] = None,
	) -> None:
		self.executor: Executor = executor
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
		self.lock: LockType = Lock()
		self.active: dict[int, type[Task]] = {}
		self.completed: dict[type[Task], float] = {}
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

	def stop(self) -> None:
		"""
		새 제출을 중단하고 실행 중인 작업이 끝나기를 요청한다.
		"""
		with self.lock:
			self.stopped.set()
		return

	def receive(self) -> None:
		while True:
			message: Optional[tuple[Optional[int], bool, object]] = self.executor.receive()
			if message is None:
				break
			task_id, success, result = message
			if not success:
				if not isinstance(result, BaseException):
					raise TypeError("Pool failure is not an exception")
				raise result
			if task_id is None or not isinstance(result, (int, float)):
				raise RuntimeError("Invalid task completion")
			task_type: type[Task] = self.active.pop(task_id)
			self.completed[task_type] = float(result)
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
			while not self.stopped.is_set():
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
							with self.lock:
								if self.stopped.is_set():
									break
								self.receive()
								task_id: int = self.executor.submit(
									Worker.execute,
									task_type,
								)
								self.active[task_id] = task_type
				delay: float = min(0.1, max(0.01, (minute + 1) * 60 - time()))
				self.stopped.wait(delay)
		except BaseException as error:
			failure = error
		finally:
			self.stop()
			try:
				self.executor.shutdown()
			except BaseException as error:
				if failure is None:
					failure = error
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
		if failure is not None:
			raise failure
		return
