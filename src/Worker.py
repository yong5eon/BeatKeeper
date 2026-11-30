from _thread import LockType
from concurrent.futures import (
	Executor,
	Future,
)
from datetime import datetime
from threading import (
	Event,
	Lock,
)
from time import time
from typing import Optional

from .Startup import startup
from .Task import (
	Task,
	execute_task,
)


def execute_occurrence(task_type: type[Task]) -> tuple[object, float]:
	"""
	실행 결과와 생명주기가 끝난 시각을 함께 반환한다.
	"""
	result: object = execute_task(task_type)
	completed_at: float = time()
	return result, completed_at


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

	def run(self) -> None:
		"""
		현재 분을 제외하고 이후 발생을 감시하며 실패를 호출자에게 전파한다.
		"""
		futures: dict[type[Task], Future[tuple[object, float]]] = {}
		last_minute: int = int(time() // 60)
		failure: Optional[BaseException] = None
		try:
			startup(self)
			while not self.stopped.is_set():
				now: float = time()
				minute: int = int(now // 60)
				busy_at_boundary: set[type[Task]] = set()
				for task_type, future in list(futures.items()):
					if future.done():
						result: tuple[object, float] = future.result()
						completed_at: float = result[1]
						if completed_at < (minute + 1) * 60:
							if minute > last_minute and completed_at >= minute * 60:
								busy_at_boundary.add(task_type)
							del futures[task_type]
				if minute > last_minute:
					last_minute = minute
					local_time: datetime = datetime.fromtimestamp(minute * 60)
					for task_type in self.tasks:
						if (
							task_type not in futures
							and task_type not in busy_at_boundary
							and task_type.cron.matches(local_time)
						):
							with self.lock:
								if self.stopped.is_set():
									break
								for pending in futures.values():
									if pending.done():
										pending.result()
								futures[task_type] = self.executor.submit(
									execute_occurrence,
									task_type,
								)
				delay: float = min(0.1, max(0.01, (minute + 1) * 60 - time()))
				self.stopped.wait(delay)
		except BaseException as error:
			failure = error
		finally:
			self.stop()
			for future in futures.values():
				try:
					future.result()
				except BaseException as error:
					if failure is None:
						failure = error
			try:
				self.executor.shutdown(wait=True)
			except BaseException as error:
				if failure is None:
					failure = error
		if failure is not None:
			raise failure
		return
