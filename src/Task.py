from abc import (
	ABC,
	abstractmethod,
)
from typing import (
	Optional,
	Sequence,
	Union,
)

from .Cron import Cron
from .Properties import Properties


class TaskSetup(ABC):
	"""
	작업 실행 전 callback 계약이다.
	"""

	@abstractmethod
	def __call__(
		self,
		task: "Task",
	) -> None:
		raise NotImplementedError


class TaskComplete(ABC):
	"""
	작업 성공 후 callback 계약이다.
	"""

	@abstractmethod
	def __call__(
		self,
		task: "Task",
		result: object,
	) -> None:
		raise NotImplementedError


class TaskError(ABC):
	"""
	작업 실패 시 callback 계약이다.
	"""

	@abstractmethod
	def __call__(
		self,
		task: "Task",
		error: Exception,
	) -> None:
		raise NotImplementedError


class Task(ABC):
	"""
	각 작업의 lifecycle과 클래스별 일정을 정의한다.
	"""

	properties: Properties
	cron: Cron
	setups: tuple[TaskSetup, ...] = ()
	completes: tuple[TaskComplete, ...] = ()
	errors: tuple[TaskError, ...] = ()

	def __init_subclass__(
		cls,
		*,
		properties: Properties,
		setups: Optional[Union[TaskSetup, Sequence[TaskSetup]]] = None,
		completes: Optional[Union[TaskComplete, Sequence[TaskComplete]]] = None,
		errors: Optional[Union[TaskError, Sequence[TaskError]]] = None,
		**kwargs: object,
	) -> None:
		if not isinstance(properties, Properties):
			raise TypeError("properties는 Properties 인스턴스여야 합니다")
		super().__init_subclass__(**kwargs)
		cls.properties = properties
		cls.cron = Cron(properties)
		if setups is not None:
			cls.setups = tuple(setups) if isinstance(setups, Sequence) else (setups,)
		if completes is not None:
			cls.completes = tuple(completes) if isinstance(completes, Sequence) else (completes,)
		if errors is not None:
			cls.errors = tuple(errors) if isinstance(errors, Sequence) else (errors,)
		for hooks in (
			cls.setups,
			cls.completes,
			cls.errors,
		):
			if not all(callable(hook) for hook in hooks):
				raise TypeError("Task hooks must be callable")
		return

	@abstractmethod
	def run(self) -> object:
		"""
		작업을 수행하고 결과를 반환한다.
		"""
		raise NotImplementedError

	@staticmethod
	def execute(task_type: type["Task"]) -> object:
		"""
		실행 풀에서 새 인스턴스의 lifecycle을 수행한다.
		"""
		instance: Task = task_type()
		try:
			for setup in task_type.setups:
				setup(instance)
			result: object = instance.run()
			for complete in task_type.completes:
				complete(instance, result)
		except Exception as error:
			for handler in task_type.errors:
				handler(instance, error)
			raise
		return result
