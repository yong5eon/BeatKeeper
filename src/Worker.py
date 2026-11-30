from _thread import LockType
from datetime import datetime
from threading import (
	Event,
	Lock,
)
from time import time
from typing import Optional

from .Startup import startup
from .Executor import Executor
from .Task import Task


def execute_occurrence(task_type: type[Task]) -> float:
	"""
	실행 결과와 생명주기가 끝난 시각을 함께 반환한다.
	"""
	Task.execute(task_type)
	completed_at: float = time()
	return completed_at


class Worker:
	"""
	등록된 작업을 로컬 분 경계에 실행하고 제출된 작업을 정리한다.
	"""

	def __init__(
		self,
		executor: Executor,
	) -> None:
		self.executor: Executor = executor
		self.tasks: list[type[Task]] = []
		self.stopped: Event = Event()
		self.lock: LockType = Lock()
		self.active: dict[int, type[Task]] = {}
		self.completed: dict[type[Task], float] = {}
		return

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
									execute_occurrence,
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
		if failure is not None:
			raise failure
		return
