from abc import (
	ABC,
	abstractmethod,
)
from logging import (
	Logger,
	getLogger,
)
from os import cpu_count
from signal import (
	SIGINT,
	SIG_IGN,
	signal,
)
from typing import (
	Callable,
	Optional,
	Sequence,
	Union,
)

from .Executor import Executor


class PoolSetup(ABC):
	"""
	실행 환경이 준비될 때 호출되는 hook 계약이다.
	"""

	@abstractmethod
	def __call__(self) -> None:
		raise NotImplementedError


class IgnoreInterrrupt(PoolSetup):
	def __call__(self) -> None:
		signal(SIGINT, SIG_IGN)
		return


class PoolCleanup(ABC):
	"""
	실행 환경이 종료될 때 호출되는 hook 계약이다.
	"""

	@abstractmethod
	def __call__(self) -> None:
		raise NotImplementedError


class Pool(Executor):
	logger: Logger = getLogger("Pool")

	@staticmethod
	def cb(
		hooks: Optional[Union[Callable[[], None], Sequence[Callable[[], None]]]],
	) -> tuple[Callable[[], None], ...]:
		result: tuple[Callable[[], None], ...]
		if hooks is None:
			result = ()
		elif isinstance(hooks, Sequence):
			result = tuple(hooks)
		else:
			result = (hooks,)
		if not all(callable(hook) for hook in result):
			raise TypeError("Pool hooks must be callable")
		return result

	@staticmethod
	def resolve_pool_size(max: Optional[int]) -> int:
		if max is None:
			return cpu_count() or 1
		if isinstance(max, bool) or not isinstance(max, int) or max < 1:
			raise ValueError("Pool size must be a positive integer")
		return max

	def __init__(
		self,
		max: Optional[int] = None,
		setups: Optional[Union[PoolSetup, Sequence[PoolSetup]]] = None,
		cleanups: Optional[Union[PoolCleanup, Sequence[PoolCleanup]]] = None,
		process: bool = False,
	) -> None:
		size: int = self.resolve_pool_size(max)
		super().__init__(
			size,
			self.cb(setups),
			self.cb(cleanups),
			process=process,
		)
		return

	def size(self) -> int:
		return self.max

	def count(self) -> int:
		with self.lock:
			return len(self.pending)

	def stop(self) -> None:
		self.shutdown()
		return


class ThreadPool(Pool):
	logger: Logger = getLogger("ThreadPool")

	def __init__(
		self,
		max: Optional[int] = None,
		setups: Optional[Union[PoolSetup, Sequence[PoolSetup]]] = None,
		cleanups: Optional[Union[PoolCleanup, Sequence[PoolCleanup]]] = None,
	) -> None:
		super().__init__(
			max,
			setups,
			cleanups,
		)
		return


class ProcessPool(Pool):
	logger: Logger = getLogger("ProcessPool")

	def __init__(
		self,
		max: Optional[int] = None,
		setups: Optional[Union[PoolSetup, Sequence[PoolSetup]]] = None,
		cleanups: Optional[Union[PoolCleanup, Sequence[PoolCleanup]]] = None,
	) -> None:
		super().__init__(
			max,
			setups,
			cleanups,
			process=True,
		)
		self.setups = (IgnoreInterrrupt(), *self.setups)
		return
