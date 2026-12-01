from socketserver import ThreadingMixIn
from logging import (
	Logger,
	getLogger,
)
from threading import (
	Event,
	Thread,
)
from types import TracebackType
from typing import (
	Callable,
	Optional,
	Sequence,
	TYPE_CHECKING,
)
from urllib.parse import unquote_to_bytes
from wsgiref.simple_server import (
	make_server,
	WSGIRequestHandler,
	WSGIServer,
)

from .Extension import (
	Extension,
	Response,
)

if TYPE_CHECKING:
	# Worker도 Inspector를 소유하므로 실행 시 순환 import를 피한다.
	from .Worker import Worker


class ThreadedWSGIServer(
	ThreadingMixIn,
	WSGIServer,
):
	daemon_threads = True
	block_on_close = False


class Inspector:
	"""
	Worker와 함께 시작하는 확장 가능한 로컬 진단용 HTTP 서버다.
	요청 스레드는 daemon이며 종료 시 장시간의 요청을 기다리지 않는다.
	"""

	logger: Logger = getLogger("Inspector")

	def __init__(
		self,
		host: str = "127.0.0.1",
		port: int = 9999,
		exts: Sequence[Extension] = (),
	) -> None:
		if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
			raise ValueError("Inspector port must be between 0 and 65535")
		self.host: str = host
		self.port: int = port
		self.exts: tuple[Extension, ...] = tuple(exts)
		self.routes: dict[str, Extension] = {}
		for extension in self.exts:
			if not isinstance(extension, Extension):
				raise TypeError("Inspector extensions must inherit Extension")
			# WSGI PATH_INFO는 URL 바이트를 Latin-1로 해석한 문자열이다.
			path: str = unquote_to_bytes(extension.path).decode("latin-1")
			if path in self.routes:
				raise ValueError("Duplicate Extension path: " + extension.path)
			self.routes[path] = extension
		self.worker: Optional["Worker"] = None
		self.server: Optional[WSGIServer] = None
		self.thread: Optional[Thread] = None
		self.stopped: Event = Event()
		self.failure: Optional[BaseException] = None
		return

	@property
	def running(self) -> bool:
		return (
			self.worker is not None
			and self.worker.running.is_set()
			and not self.worker.stopped.is_set()
			and not self.worker.stop_requested
			and not self.stopped.is_set()
			and self.failure is None
		)

	def start(
		self,
		worker: "Worker",
	) -> None:
		"""
		Extension을 시작한 다음 bind한다. 실패 시에도 소켓을 남기지 않는다.
		"""
		if self.server is not None:
			raise RuntimeError("Inspector is already started")
		self.worker = worker
		self.failure = None
		self.stopped.clear()
		for extension in self.exts:
			extension.start(self)
		server: WSGIServer = make_server(
			self.host,
			self.port,
			self,
			server_class=ThreadedWSGIServer,
			handler_class=WSGIRequestHandler,
		)
		self.server = server
		# handle_request의 유한 대기로 기동 직후 스레드가 실패해도
		# serve_forever/shutdown 간 대기에 의한 deadlock을 피한다.
		server.timeout = 0.1
		thread: Thread = Thread(
			target=self.serve,
			name="BeatKeeper-Inspector",
			daemon=True,
		)
		self.thread = thread
		try:
			thread.start()
		except BaseException:
			self.stopped.set()
			self.thread = None
			self.server = None
			server.server_close()
			raise
		return

	def serve(self) -> None:
		try:
			server: Optional[WSGIServer] = self.server
			if server is None:
				raise RuntimeError("Inspector server is not started")
			while not self.stopped.is_set():
				server.handle_request()
		except BaseException as error:
			self.failure = error
			self.stopped.set()
			self.logger.exception("Inspector 서버가 실패했습니다")
		return

	def check(self) -> None:
		"""
		서버 스레드의 실패를 Worker 호출자에게 전달한다.
		"""
		if self.failure is not None:
			raise self.failure
		return

	def stop(self) -> None:
		self.stopped.set()
		try:
			if self.thread is not None:
				self.thread.join()
		finally:
			if self.server is not None:
				self.server.server_close()
			self.thread = None
			self.server = None
		self.check()
		return

	def begin(
		self,
		task: str,
	) -> tuple[tuple[Extension, object], ...]:
		contexts: list[tuple[Extension, object]] = []
		try:
			for extension in self.exts:
				context: object = extension.begin(task)
				contexts.append((
					extension,
					context,
				))
		except BaseException:
			try:
				self.end(task, tuple(contexts), None)
			except BaseException:
				self.logger.exception("Inspector begin 실패 처리 중 end hook이 실패했습니다")
			raise
		return tuple(contexts)

	def end(
		self,
		task: str,
		contexts: tuple[tuple[Extension, object], ...],
		success: Optional[bool],
	) -> None:
		failure: Optional[BaseException] = None
		for extension, context in contexts:
			try:
				extension.end(task, context, success)
			except BaseException as error:
				if failure is None:
					failure = error
				else:
					self.logger.exception("추가 Inspector end hook이 실패했습니다")
		if failure is not None:
			raise failure
		return

	def __call__(
		self,
		environ: dict[str, object],
		start_response: Callable[
			[
				str,
				list[tuple[str, str]],
				Optional[tuple[type[BaseException], BaseException, TracebackType]],
			],
			Callable[[bytes], object],
		],
	) -> list[bytes]:
		environ["wsgi.multithread"] = True
		extension: Optional[Extension] = self.routes.get(str(environ.get("PATH_INFO", "")))
		method: str = str(environ.get("REQUEST_METHOD", "GET"))
		response: Response
		if extension is None:
			response = Response(
				"404 Not Found",
				b"Not Found",
			)
		elif method not in extension.methods:
			response = Response(
				"405 Method Not Allowed",
				b"Method Not Allowed",
				headers=((
					"Allow",
					", ".join(extension.methods),
				),),
			)
		else:
			response = extension.handle(self, environ)
		headers: list[tuple[str, str]] = [
			(
				"Content-Type",
				response.content_type,
			),
			(
				"Content-Length",
				str(len(response.body)),
			),
			(
				"Cache-Control",
				"no-store",
			),
		]
		# 프레이밍과 캐시 정책은 Inspector가 소유한다.
		headers.extend(
			(
				name,
				value,
			)
			for name, value in response.headers
			if name.lower() not in (
				"content-type",
				"content-length",
				"cache-control",
			)
		)
		start_response(response.status, headers, None)
		return [] if method == "HEAD" else [response.body]
