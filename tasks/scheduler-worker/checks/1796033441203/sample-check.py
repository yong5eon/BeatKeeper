from threading import Timer

from BeatKeeper import Worker
from samples import sample


class TimedWorker(Worker):
	def run(self) -> None:
		timer: Timer = Timer(70, self.stop)
		timer.start()
		try:
			super().run()
		finally:
			timer.cancel()
		return


if __name__ == "__main__":
	sample.Worker = TimedWorker
	sample.main()
	print("sample shutdown complete", flush=True)
