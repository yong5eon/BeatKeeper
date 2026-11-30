from multiprocessing import get_context
from multiprocessing.managers import SyncManager
from pickle import (
	dumps,
	loads,
)
from queue import (
	Empty,
	Queue,
)
from threading import (
	Lock,
	Thread,
)
from typing import (
	Any,
	Callable,
	Optional,
	Sequence,
)


class Executor:
	@staticmethod
	def cleanup(cleanup_hooks: Sequence[Callable[[], None]]) -> None:
		failure: Optional[BaseException] = None
		for cleanup in cleanup_hooks:
			try:
				cleanup()
			except BaseException as error:
				if failure is not None:
					error.__context__ = failure
				failure = error
		if failure is not None:
			raise failure
		return

	@staticmethod
	def send(
		outgoing: Any,
		message: tuple[Optional[int], bool, object],
		process: bool,
	) -> None:
		if process:
			try:
				payload: bytes = dumps(message)
			except Exception as error:
				payload = dumps((
					message[0],
					False,
					RuntimeError("Cannot serialize execution outcome: " + repr(error)),
				))
			outgoing.put(payload)
		else:
			outgoing.put(message)
		return

	@staticmethod
	def execute(
		incoming: Any,
		outgoing: Any,
		setups: Sequence[Callable[[], None]],
		cleanup_hooks: Sequence[Callable[[], None]],
		process: bool,
	) -> None:
		ready: bool = False
		try:
			for setup in setups:
				setup()
			ready = True
			while True:
				message: Any = incoming.get()
				if message is None:
					break
				task_id: int
				payload: Any
				task_id, payload = message
				try:
					function: Callable[..., Any]
					args: tuple[Any, ...]
					kwargs: dict[str, Any]
					function, args, kwargs = loads(payload) if process else payload
					result: Any = function(*args, **kwargs)
				except BaseException as error:
					Executor.send(outgoing, (task_id, False, error), process)
				else:
					Executor.send(outgoing, (task_id, True, result), process)
		except BaseException as error:
			Executor.send(outgoing, (None, False, error), process)
		finally:
			if ready:
				try:
					Executor.cleanup(cleanup_hooks)
				except BaseException as error:
					Executor.send(outgoing, (None, False, error), process)
		return

	def __init__(
		self,
		max_workers: int,
		setups: Sequence[Callable[[], None]],
		cleanups: Sequence[Callable[[], None]],
		process: bool = False,
	) -> None:
		self.max_workers: int = max_workers
		self.setups: Sequence[Callable[[], None]] = setups
		self.cleanups: Sequence[Callable[[], None]] = cleanups
		self.process: bool = process
		self.lock: Lock = Lock()
		self.workers: list[Any] = []
		self.incoming: Any = None
		self.outgoing: Any = None
		self.manager: Optional[SyncManager] = None
		self.started: bool = False
		self.closed: bool = False
		self.sequence: int = 0
		self.pending: set[int] = set()
		return

	def start(self) -> None:
		self.started = True
		try:
			if self.process:
				context = get_context("spawn")
				self.incoming = context.Queue()
				self.manager = context.Manager()
				self.outgoing = self.manager.Queue()
			else:
				context = None
				self.incoming = Queue()
				self.outgoing = Queue()
			for index in range(self.max_workers):
				args = (
					self.incoming,
					self.outgoing,
					self.setups,
					self.cleanups,
					self.process,
				)
				if context is not None:
					worker = context.Process(target=Executor.execute, args=args)
				else:
					worker = Thread(target=Executor.execute, args=args, name=f"PoolWorker-{index}")
				worker.start()
				self.workers.append(worker)
		except BaseException:
			for _ in self.workers:
				self.incoming.put(None)
			for worker in self.workers:
				worker.join()
			if self.process and self.incoming is not None:
				self.incoming.close()
				self.incoming.join_thread()
			if self.manager is not None:
				self.manager.shutdown()
			self.closed = True
			raise
		return

	def submit(
		self,
		fn: Callable[..., Any],
		/,
		*args: Any,
		**kwargs: Any,
	) -> int:
		payload: Any = (fn, args, kwargs)
		if self.process:
			payload = dumps(payload)
		with self.lock:
			if self.closed:
				raise RuntimeError("Pool is closed")
			if not self.started:
				self.start()
			task_id: int = self.sequence
			self.sequence += 1
			self.incoming.put((task_id, payload))
			self.pending.add(task_id)
		return task_id

	def receive(
		self,
		timeout: float = 0,
	) -> Optional[tuple[Optional[int], bool, object]]:
		if not self.started:
			return None
		try:
			message: Any = self.outgoing.get(timeout=timeout)
		except Empty:
			if not self.closed and any(not worker.is_alive() for worker in self.workers):
				raise RuntimeError("Pool worker exited unexpectedly")
			return None
		if self.process:
			message = loads(message)
		task_id: Optional[int]
		success: bool
		result: object
		task_id, success, result = message
		if task_id is not None:
			with self.lock:
				self.pending.remove(task_id)
		return task_id, success, result

	def shutdown(self) -> None:
		with self.lock:
			if self.closed:
				return
			self.closed = True
			for _ in self.workers:
				self.incoming.put(None)
		for worker in self.workers:
			worker.join()
		failure: Optional[BaseException] = None
		try:
			while self.started:
				message: Optional[tuple[Optional[int], bool, object]] = self.receive()
				if message is None:
					break
				_, success, result = message
				if not success and failure is None:
					if not isinstance(result, BaseException):
						raise TypeError("Pool failure is not an exception")
					failure = result
		finally:
			if self.process and self.started:
				if self.pending:
					self.incoming.cancel_join_thread()
				self.incoming.close()
				if not self.pending:
					self.incoming.join_thread()
				if self.manager is not None:
					self.manager.shutdown()
		if failure is not None:
			raise failure
		if self.pending:
			raise RuntimeError("Pool stopped before all tasks completed")
		if self.process and any(worker.exitcode != 0 for worker in self.workers):
			raise RuntimeError("Pool worker exited unexpectedly")
		return

	def __enter__(self) -> "Executor":
		return self

	def __exit__(self, *args: object) -> None:
		self.shutdown()
		return
