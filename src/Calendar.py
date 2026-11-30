from typing import (
	Optional,
	Union,
)


class CalendarPattern(str):
	"""
	단일 값 또는 시작과 끝이 포함된 cron 범위를 표현한다.
	"""

	def __new__(
		cls,
		start: Union[str, int],
		end: Optional[Union[str, int]] = None,
	) -> "CalendarPattern":
		if isinstance(start, bool) or not isinstance(start, (str, int)):
			raise TypeError("시작 값은 문자열 또는 정수여야 합니다")
		if end is not None and (isinstance(end, bool) or not isinstance(end, (str, int))):
			raise TypeError("끝 값은 문자열 또는 정수여야 합니다")
		pattern: str = str(start)
		if end is not None:
			pattern = f"{pattern}-{end}"
		return super().__new__(cls, pattern)


class Weekday(CalendarPattern):
	"""
	요일 상수와 cron 요일 범위를 제공한다.
	"""

	SUNDAY: str = "SUN"
	MONDAY: str = "MON"
	TUESDAY: str = "TUE"
	WEDNESDAY: str = "WED"
	THURSDAY: str = "THU"
	FRIDAY: str = "FRI"
	SATURDAY: str = "SAT"


class Month(CalendarPattern):
	"""
	월 상수와 cron 월 범위를 제공한다.
	"""

	JANUARY: str = "JAN"
	FEBRUARY: str = "FEB"
	MARCH: str = "MAR"
	APRIL: str = "APR"
	MAY: str = "MAY"
	JUNE: str = "JUN"
	JULY: str = "JUL"
	AUGUST: str = "AUG"
	SEPTEMBER: str = "SEP"
	OCTOBER: str = "OCT"
	NOVEMBER: str = "NOV"
	DECEMBER: str = "DEC"
