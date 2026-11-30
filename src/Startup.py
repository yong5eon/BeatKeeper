import sys
from os import (
	environ,
	getpid,
)
from typing import (
	Callable,
	Sequence,
	TYPE_CHECKING,
)

from .Pool import Pool
from .Properties import Properties

if TYPE_CHECKING:
	from .Worker import Worker


LOGO: str = (
	"####   #####   ###   #####  #   #  #####  #####  ####   #####  ####\n"
	"#   #  #      #   #    #    #  #   #      #      #   #  #      #   #\n"
	"####   ####   #####    #    ###    ####   ####   ####   ####   ####\n"
	"#   #  #      #   #    #    #  #   #      #      #      #      #  #\n"
	"####   #####  #   #    #    #   #  #####  #####  #      #####  #   #\n"
	"\n"
	"Keep your tasks in rhythm."
)


def hook_names(hooks: Sequence[Callable[..., object]]) -> str:
	if not hooks:
		return "-"
	names: list[str] = [
		getattr(hook, "__qualname__", type(hook).__qualname__)
		for hook in hooks
	]
	return ", ".join(names)


def startup(
	worker: "Worker",
) -> None:
	"""
	워커 시작 시 실행 환경과 등록된 작업을 표시한다.
	"""
	logo: str = LOGO
	title: str = "Starting Worker"
	if sys.stdout.isatty() and not environ.get("NO_COLOR"):
		colors: tuple[str, ...] = (
			"\033[38;5;39m",
			"\033[38;5;45m",
			"\033[38;5;51m",
			"\033[38;5;45m",
			"\033[38;5;39m",
		)
		logo_lines: list[str] = LOGO.splitlines()
		for index, color in enumerate(colors):
			logo_lines[index] = f"{color}{logo_lines[index]}\033[0m"
		logo = "\n".join(logo_lines)
		title = f"\033[1;38;5;51m{title}\033[0m"
	lines: list[str] = [
		logo,
		"",
		title,
		f"  PID: {getpid()}",
	]
	if isinstance(worker.executor, Pool):
		pool: Pool = worker.executor
		lines.append(f"  Pool: {type(pool).__qualname__} (concurrency={pool.size()})")
		lines.append(f"    setups: {hook_names(pool.setups)}")
		lines.append(f"    cleanups: {hook_names(pool.cleanups)}")
	else:
		lines.append(f"  Executor: {type(worker.executor).__qualname__}")
	lines.append(f"  Tasks: {len(worker.tasks)} tasks")
	for task in worker.tasks:
		properties: Properties = task.properties
		lines.append(f"    - {task.__qualname__}")
		lines.append(
			f"      minute={properties.minute!r} hour={properties.hour!r} "
			f"day={properties.day!r} month={properties.month!r} "
			f"weekday={properties.weekday!r}"
		)
		lines.append(f"      setups: {hook_names(task.setups)}")
		lines.append(f"      completes: {hook_names(task.completes)}")
		lines.append(f"      errors: {hook_names(task.errors)}")
	print("\n".join(lines) + "\n", flush=True)
	return
