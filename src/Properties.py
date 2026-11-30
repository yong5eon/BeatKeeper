from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class Properties:
	"""
	개별 cron 필드 패턴을 담는다.
	"""

	minute: str = "*"
	hour: str = "*"
	day: str = "*"
	month: str = "*"
	weekday: str = "*"

	def __post_init__(self) -> None:
		patterns: tuple[tuple[str, str], ...] = (
			("minute", self.minute),
			("hour", self.hour),
			("day", self.day),
			("month", self.month),
			("weekday", self.weekday),
		)
		for name, pattern in patterns:
			if not isinstance(pattern, str):
				raise TypeError(f"{name} 패턴은 문자열이어야 합니다")
		return
