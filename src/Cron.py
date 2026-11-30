from datetime import datetime
from typing import (
	FrozenSet,
	Mapping,
	Tuple,
)

from .Properties import Properties


MONTHS: Mapping[str, int] = dict(zip(
	(
		"JAN",
		"FEB",
		"MAR",
		"APR",
		"MAY",
		"JUN",
		"JUL",
		"AUG",
		"SEP",
		"OCT",
		"NOV",
		"DEC",
	),
	range(1, 13),
))
DAYS: Mapping[str, int] = dict(zip(
	(
		"SUN",
		"MON",
		"TUE",
		"WED",
		"THU",
		"FRI",
		"SAT",
	),
	range(7),
))


def parse_value(
	text: str,
	minimum: int,
	maximum: int,
	names: Mapping[str, int],
) -> int:
	value: int
	if text.upper() in names:
		value = names[text.upper()]
	elif text.isascii() and text.isdecimal():
		value = int(text)
	else:
		raise ValueError(f"잘못된 cron 값: {text!r}")
	if not minimum <= value <= maximum:
		raise ValueError(f"cron 값 범위 초과: {text!r}")
	return value


def parse_field(
	text: str,
	minimum: int,
	maximum: int,
	names: Mapping[str, int],
) -> Tuple[FrozenSet[int], bool]:
	"""
	필드의 값과 wildcard 포함 여부를 검증한다.
	"""
	values: set[int] = set()
	wildcard: bool = False
	for item in text.split(","):
		parts: list[str] = item.split("/")
		if len(parts) > 2 or not parts[0]:
			raise ValueError(f"잘못된 cron 항목: {item!r}")
		base: str = parts[0]
		step: int = 1
		if len(parts) == 2:
			if not parts[1].isascii() or not parts[1].isdecimal():
				raise ValueError(f"잘못된 cron 단계: {item!r}")
			step = int(parts[1])
			if step < 1 or (base != "*" and "-" not in base):
				raise ValueError(f"잘못된 cron 단계: {item!r}")
		if base == "*":
			wildcard = True
			start: int = minimum
			end: int = maximum
		elif "-" in base:
			bounds: list[str] = base.split("-")
			if len(bounds) != 2:
				raise ValueError(f"잘못된 cron 범위: {item!r}")
			start = parse_value(bounds[0], minimum, maximum, names)
			end = parse_value(bounds[1], minimum, maximum, names)
			if start > end:
				raise ValueError(f"역순 cron 범위: {item!r}")
		else:
			start = parse_value(base, minimum, maximum, names)
			end = start
		values.update(range(start, end + 1, step))
	return frozenset(values), wildcard


class Cron:
	"""
	Properties의 필드 패턴을 검증하고 로컬 시각과 비교한다.
	"""

	def __init__(
		self,
		properties: Properties,
	) -> None:
		if not isinstance(properties, Properties):
			raise TypeError("cron 설정은 Properties 인스턴스여야 합니다")
		self.minutes: FrozenSet[int] = parse_field(properties.minute, 0, 59, {})[0]
		self.hours: FrozenSet[int] = parse_field(properties.hour, 0, 23, {})[0]
		self.month_days: FrozenSet[int]
		self.month_day_wildcard: bool
		self.month_days, self.month_day_wildcard = parse_field(
			properties.day,
			1,
			31,
			{},
		)
		self.months: FrozenSet[int] = parse_field(properties.month, 1, 12, MONTHS)[0]
		days: FrozenSet[int]
		self.week_day_wildcard: bool
		days, self.week_day_wildcard = parse_field(
			properties.weekday,
			0,
			7,
			DAYS,
		)
		self.week_days: FrozenSet[int] = frozenset(day % 7 for day in days)
		return

	def matches(
		self,
		local_time: datetime,
	) -> bool:
		"""
		시스템 로컬 시각의 분이 표현식과 일치하는지 판정한다.
		"""
		if (
			local_time.minute not in self.minutes
			or local_time.hour not in self.hours
			or local_time.month not in self.months
		):
			return False
		month_day_matches: bool = local_time.day in self.month_days
		week_day_matches: bool = (local_time.weekday() + 1) % 7 in self.week_days
		if self.month_day_wildcard or self.week_day_wildcard:
			return month_day_matches and week_day_matches
		return month_day_matches or week_day_matches
