from signal import (
	SIGINT,
	signal,
)

from BeatKeeper import (
	Inspector,
	Month,
	Properties,
	ProcessPool,
	ThreadPool,
	Task,
	TaskComplete,
	Weekday,
	Worker,
)
from BeatKeeper.Extensions import (
	Metrics,
	Ping,
	Status,
)


class PrintResult(TaskComplete):
	def __call__(
		self,
		task: Task,
		result: object,
	) -> None:
		if result != "완료":
			raise RuntimeError("결과 불일치")
		print(f"작업 결과: {result}", flush=True)
		return


class SampleTask(
	Task,
	properties=Properties(),
	completes=PrintResult(),
):
	"""
	매 분 작업을 실행하는 예제다.
	"""

	def run(self) -> str:
		print("작업 실행", flush=True)
		return "완료"


class EveryFiveMinutesTask(
	Task,
	properties=Properties(minute="*/5"),
):
	"""
	매시 0, 5, 10, ... 55분에 실행한다. */5는 5분 간격이다.
	"""

	def run(self) -> None:
		print("[5분마다] 상태 확인", flush=True)
		return


class HourlyTask(
	Task,
	properties=Properties(minute="0"),
):
	"""
	매시간 정각에 실행한다. 생략된 hour는 모든 시간을 뜻한다.
	"""

	def run(self) -> None:
		print("[매시간 정각] 통계 수집", flush=True)
		return


class DailyTask(
	Task,
	properties=Properties(
		minute="30",
		hour="9",
	),
):
	"""
	매일 오전 9시 30분에 실행한다. 시간은 0부터 23까지 지정한다.
	"""

	def run(self) -> None:
		print("[매일 09:30] 일일 보고", flush=True)
		return


class WeekdayTask(
	Task,
	properties=Properties(
		minute="0",
		hour="18",
		weekday=Weekday(Weekday.MONDAY, Weekday.FRIDAY),
	),
):
	"""
	월요일부터 금요일까지 오후 6시에 실행한다.
	"""

	def run(self) -> None:
		print("[평일 18:00] 업무 마감", flush=True)
		return


class MonthlyTask(
	Task,
	properties=Properties(
		minute="0",
		hour="0",
		day="1",
	),
):
	"""
	매월 1일 자정에 실행한다.
	"""

	def run(self) -> None:
		print("[매월 1일 00:00] 월간 집계", flush=True)
		return


class YearlyTask(
	Task,
	properties=Properties(
		minute="0",
		hour="0",
		day="1",
		month=Month.JANUARY,
	),
):
	"""
	매년 1월 1일 자정에 실행한다.
	"""

	def run(self) -> None:
		print("[매년 1월 1일 00:00] 연간 집계", flush=True)
		return


def main() -> None:
	worker: Worker = Worker(
		ProcessPool(),
		# ThreadPool(),
		inspector=Inspector(
			exts=(
				Ping(),
				Metrics(),
				Status(),
			)
		),
	)
	worker.register(SampleTask)
	worker.register(EveryFiveMinutesTask)
	worker.register(HourlyTask)
	worker.register(DailyTask)
	worker.register(WeekdayTask)
	worker.register(MonthlyTask)
	worker.register(YearlyTask)
	previous = signal(SIGINT, worker.stop)
	try:
		worker.run()
	except KeyboardInterrupt:
		print("종료합니다.", flush=True)
	finally:
		signal(SIGINT, previous)
	print("종료했습니다.", flush=True)
	return


if __name__ == "__main__":
	main()
