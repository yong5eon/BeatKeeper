from json import dumps

from ..Extension import (
	Extension,
	Response,
)
from ..Inspector import Inspector


class Ping(Extension):
	"""
	Worker의 실행 상태만 판정한다. scheduler 정체는 탐지하지 않는다.
	"""

	def __init__(
		self,
		path: str = "/ping",
	) -> None:
		super().__init__(path)
		return

	def __call__(
		self,
		inspector: Inspector,
	) -> Response:
		running: bool = inspector.running
		body: bytes = dumps({"status": "ok" if running else "unavailable"}).encode("utf-8")
		return Response(
			status="200 OK" if running else "503 Service Unavailable",
			body=body,
			content_type="application/json; charset=utf-8",
		)
