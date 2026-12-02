from html import escape
from importlib.resources import files
from json import dumps
from string import Template
from typing import Optional

from ..Extension import (
	Extension,
	Response,
)
from ..Inspector import Inspector
from .Metrics import Metrics


class Status(Extension):
	"""
	등록된 단일 Metrics의 snapshot을 JSON과 HTML 화면에서 공유한다.
	"""

	def __init__(
		self,
		path: str = "/status",
		*,
		title: str = "BeatKeeper",
		description: Optional[str] = None,
	) -> None:
		super().__init__(path)
		if not isinstance(title, str) or not title:
			raise ValueError("Status title must be a nonempty string")
		if description is not None and not isinstance(description, str):
			raise TypeError("Status description must be a string or None")
		self.title: str = title
		self.description: Optional[str] = description
		self.metrics: Optional[Metrics] = None
		return

	def start(
		self,
		inspector: Inspector,
	) -> None:
		metrics: list[Metrics] = [
			extension for extension in inspector.exts
			if isinstance(extension, Metrics)
		]
		if len(metrics) != 1:
			raise ValueError("Status requires exactly one registered Metrics extension")
		self.metrics = metrics[0]
		return

	def handle(
		self,
		inspector: Inspector,
		environ: dict[str, object],
	) -> Response:
		if self.metrics is None:
			raise RuntimeError("Status has not been started")
		if environ.get("HTTP_ACCEPT") == "application/json":
			return Response(
				body=dumps(
					self.metrics.snapshot(inspector),
					ensure_ascii=False,
					allow_nan=False,
				).encode("utf-8"),
				content_type="application/json; charset=utf-8",
				headers=((
					"X-Content-Type-Options",
					"nosniff",
				),),
			)
		return self(inspector)

	def __call__(
		self,
		inspector: Inspector,
	) -> Response:
		if self.metrics is None:
			raise RuntimeError("Status has not been started")
		template: Template = Template(
			files(__package__).joinpath("Status.html").read_text(encoding="utf-8")
		)
		page: str = template.substitute(
			status_title=escape(self.title),
			status_description=escape(self.description) if self.description is not None else "",
		)
		return Response(
			body=page.encode("utf-8"),
			content_type="text/html; charset=utf-8",
			headers=(
				(
					"Content-Security-Policy",
					"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
				),
				(
					"X-Content-Type-Options",
					"nosniff",
				),
				(
					"Referrer-Policy",
					"no-referrer",
				),
			),
		)
