from dataclasses import dataclass
from typing import (
	Optional,
	Sequence,
	TYPE_CHECKING,
)
from urllib.parse import (
	SplitResult,
	urlsplit,
)

if TYPE_CHECKING:
	# Inspector도 Extension을 사용하므로 타입 검사 시에만 순환 참조를 해소한다.
	from .Inspector import Inspector


@dataclass(frozen=True)
class Response:
	"""
	Extension이 반환하는 HTTP 상태, 바이트 본문과 추가 헤더다.
	"""

	status: str = "200 OK"
	body: bytes = b""
	content_type: str = "text/plain; charset=utf-8"
	headers: Sequence[tuple[str, str]] = ()


class Extension:
	"""
	경로별 HTTP 처리와 부모 Worker에서 실행되는 Task 관찰 hook이다.
	Task 식별자는 모듈과 qualified name을 결합한 문자열이다.
	"""

	methods: tuple[str, ...] = (
		"GET",
		"HEAD",
	)

	def __init__(
		self,
		path: str,
	) -> None:
		if not isinstance(path, str):
			raise ValueError("Extension path must be an absolute URL path")
		parts: SplitResult = urlsplit(path)
		if not path.startswith("/") or path.startswith("//") or parts.path != path:
			raise ValueError("Extension path must be an absolute URL path")
		self.path: str = path
		return

	def start(
		self,
		inspector: "Inspector",
	) -> None:
		return

	def begin(
		self,
		task: str,
	) -> object:
		return None

	def end(
		self,
		task: str,
		context: object,
		success: Optional[bool],
	) -> None:
		return

	def handle(
		self,
		inspector: "Inspector",
		environ: dict[str, object],
	) -> Response:
		return self(inspector)

	def __call__(
		self,
		inspector: "Inspector",
	) -> Response:
		raise NotImplementedError
