from concurrent.futures import (
	Executor as FutureExecutor,
	Future,
	InvalidStateError,
)
from multiprocessing import get_context
from pickle import (
	dumps,
	loads,
)
from queue import (
	Empty,
	Queue,
)
from threading import (
	Event,
	Lock,
	Thread,
)
from time import monotonic
from typing import (
	Any,
	Callable,
	Optional,
	Sequence,
	TypeVar,
)


Result = TypeVar("Result")


def run_cleanups(
	cleanups: Sequence[Callable[[], None]],
) -> None:
	failure: Optional[BaseException] = None
	for cleanup in cleanups:
		try:
			cleanup()
		except BaseException as error:
			if failure is not None:
				error.__context__ = failure
			failure = error
	if failure is not None:
		raise failure
	return


def thread_worker(
	worker_id: int,
	incoming: Queue[Any],
	outgoing: Queue[Any],
	setups: Sequence[Callable[[], None]],
	cleanups: Sequence[Callable[[], None]],
	stopping: Event,
) -> None:
	ready: bool = False
	stage: str = "setup"
	try:
		for setup in setups:
			setup()
		ready = True
		outgoing.put(("ready", worker_id))
		stage = "execution"
		while True:
			message: Any = incoming.get()
			if message is None:
				break
			task_id: int
			function: Callable[..., Any]
			args: tuple[Any, ...]
			kwargs: dict[str, Any]
			task_id, function, args, kwargs = message
			if stopping.is_set():
				continue
			try:
				result: Any = function(*args, **kwargs)
			except BaseException as error:
				outgoing.put(("task", task_id, False, error))
			else:
				outgoing.put(("task", task_id, True, result))
	except BaseException as error:
		outgoing.put(("failure", worker_id, stage, error))
	finally:
		if ready:
			try:
				run_cleanups(cleanups)
			except BaseException as error:
				outgoing.put(("failure", worker_id, "cleanup", error))
		outgoing.put(("done", worker_id))
	return


def send_process_message(
	outgoing: Any,
	message: tuple[Any, ...],
) -> None:
	try:
		payload: bytes = dumps(message)
	except BaseException as error:
		if message[0] == "task":
			payload = dumps((
				"task",
				message[1],
				False,
				RuntimeError("Cannot serialize task outcome: " + repr(error)),
			))
		else:
			payload = dumps((
				"failure",
				message[1],
				"serialization",
				RuntimeError("Cannot serialize pool lifecycle error: " + repr(error)),
			))
	outgoing.put(payload)
	return


def process_worker(
	worker_id: int,
	incoming: Any,
	outgoing: Any,
	setups: Sequence[Callable[[], None]],
	cleanups: Sequence[Callable[[], None]],
	stopping: Any,
) -> None:
	ready: bool = False
	stage: str = "setup"
	try:
		for setup in setups:
			setup()
		ready = True
		send_process_message(outgoing, ("ready", worker_id))
		stage = "execution"
		while True:
			message: Any = incoming.get()
			if message is None:
				break
			task_id: int
			payload: bytes
			task_id, payload = message
			if stopping.is_set():
				continue
			try:
				function: Callable[..., Any]
				args: tuple[Any, ...]
				kwargs: dict[str, Any]
				function, args, kwargs = loads(payload)
				result: Any = function(*args, **kwargs)
			except BaseException as error:
				send_process_message(outgoing, ("task", task_id, False, error))
			else:
				send_process_message(outgoing, ("task", task_id, True, result))
	except BaseException as error:
		send_process_message(outgoing, ("failure", worker_id, stage, error))
	finally:
		if ready:
			try:
				run_cleanups(cleanups)
			except BaseException as error:
				send_process_message(outgoing, ("failure", worker_id, "cleanup", error))
		send_process_message(outgoing, ("done", worker_id))
	return


class Executor(FutureExecutor):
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
		self.futures: dict[int, Future[Any]] = {}
		self.workers: list[Any] = []
		self.completed_workers: set[int] = set()
		self.dead_since: dict[int, float] = {}
		self.incoming: Any = None
		self.outgoing: Any = None
		self.stopping: Any = None
		self.monitor: Optional[Thread] = None
		self.started: bool = False
		self.closed: bool = False
		self.stop_signals_sent: bool = False
		self.queues_closed: bool = False
		self.failure: Optional[BaseException] = None
		self.sequence: int = 0
		return

	def start(self) -> None:
		if self.started:
			return
		if self.process:
			context = get_context("spawn")
			self.incoming = context.Queue()
			self.outgoing = context.Queue()
			self.stopping = context.Event()
		else:
			context = None
			self.incoming = Queue()
			self.outgoing = Queue()
			self.stopping = Event()
		self.started = True
		try:
			for worker_id in range(self.max_workers):
				if self.process:
					if context is None:
						raise RuntimeError("Process context is not initialized")
					worker = context.Process(
						target=process_worker,
						args=(
							worker_id,
							self.incoming,
							self.outgoing,
							self.setups,
							self.cleanups,
							self.stopping,
						),
					)
				else:
					worker = Thread(
						target=thread_worker,
						args=(
							worker_id,
							self.incoming,
							self.outgoing,
							self.setups,
							self.cleanups,
							self.stopping,
						),
						name=f"PoolWorker-{worker_id}",
					)
				worker.start()
				self.workers.append(worker)
		except BaseException:
			self.stopping.set()
			self.send_stop_signals()
			for worker in self.workers:
				worker.join()
			self.closed = True
			raise
		self.monitor = Thread(
			target=self.collect,
			name="PoolResultCollector",
			daemon=True,
		)
		self.monitor.start()
		return

	def submit(
		self,
		fn: Callable[..., Result],
		/,
		*args: Any,
		**kwargs: Any,
	) -> Future[Result]:
		payload: Any
		if self.process:
			payload = dumps((fn, args, kwargs))
		else:
			payload = (fn, args, kwargs)
		with self.lock:
			if self.closed:
				raise RuntimeError("Pool is closed")
			if self.failure is not None:
				raise RuntimeError("Pool execution environment failed") from self.failure
			if not self.started:
				self.start()
			task_id: int = self.sequence
			self.sequence += 1
			future: Future[Result] = Future()
			future.set_running_or_notify_cancel()
			self.futures[task_id] = future
			try:
				if self.process:
					self.incoming.put((task_id, payload))
				else:
					self.incoming.put((task_id, fn, args, kwargs))
			except BaseException:
				del self.futures[task_id]
				raise
			return future

	def collect(self) -> None:
		try:
			while len(self.completed_workers) < len(self.workers):
				try:
					message: Any = self.outgoing.get(timeout=0.1)
				except Empty:
					self.check_workers()
					continue
				if self.process:
					message = loads(message)
				kind: str = message[0]
				if kind == "task":
					self.complete_task(
						message[1],
						message[2],
						message[3],
					)
				elif kind == "failure":
					self.fail(message[3])
				elif kind == "done":
					self.completed_workers.add(message[1])
		except BaseException as error:
			self.fail(error)
		return

	def complete_task(
		self,
		task_id: int,
		succeeded: bool,
		result: Any,
	) -> None:
		with self.lock:
			future: Optional[Future[Any]] = self.futures.pop(task_id, None)
		if future is not None and not future.cancelled():
			try:
				if succeeded:
					future.set_result(result)
				else:
					future.set_exception(result)
			except InvalidStateError:
				if not future.cancelled():
					raise
		return

	def check_workers(self) -> None:
		now: float = monotonic()
		for worker_id, worker in enumerate(self.workers):
			if worker_id in self.completed_workers or worker.is_alive():
				continue
			dead_since: float = self.dead_since.setdefault(worker_id, now)
			if now - dead_since < 1:
				continue
			self.completed_workers.add(worker_id)
			self.fail(RuntimeError("Pool worker exited without completing its lifecycle"))
		return

	def fail(
		self,
		error: BaseException,
	) -> None:
		with self.lock:
			if self.failure is None:
				self.failure = error
			failure: BaseException = self.failure
			self.closed = True
			self.stopping.set()
			futures: tuple[Future[Any], ...] = tuple(self.futures.values())
			self.futures.clear()
			send_signals: bool = not self.stop_signals_sent
			if send_signals:
				self.stop_signals_sent = True
		if send_signals:
			for _ in self.workers:
				self.incoming.put(None)
		for future in futures:
			if not future.done():
				try:
					future.set_exception(failure)
				except InvalidStateError:
					if not future.cancelled():
						raise
		return

	def send_stop_signals(self) -> None:
		if self.stop_signals_sent:
			return
		self.stop_signals_sent = True
		for _ in self.workers:
			self.incoming.put(None)
		return

	def shutdown(
		self,
		wait: bool = True,
		*,
		cancel_futures: bool = False,
	) -> None:
		with self.lock:
			if self.closed and self.stop_signals_sent:
				started: bool = self.started
				send_signals: bool = False
			else:
				self.closed = True
				started = self.started
				if started:
					send_signals = not self.stop_signals_sent
					if send_signals:
						self.stop_signals_sent = True
				else:
					send_signals = False
		if send_signals:
			for _ in self.workers:
				self.incoming.put(None)
		if not started:
			return
		if wait:
			for worker in self.workers:
				worker.join()
			if self.monitor is not None:
				self.monitor.join()
			if self.process and not self.queues_closed:
				self.incoming.close()
				self.outgoing.close()
				self.incoming.join_thread()
				self.outgoing.join_thread()
				self.queues_closed = True
			if self.failure is not None:
				raise RuntimeError("Pool execution environment failed") from self.failure
		return
