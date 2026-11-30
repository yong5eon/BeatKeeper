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



# https://patorjk.com/software/taag/#p=display&f=Coder+Mini&t=JustStream&x=none&v=4&h=4&w=80&we=false
LOGO = r"""
▄▄▄▄▄▄▄                     ▄▄▄   ▄▄▄
███▀▀███▄              ██   ███ ▄███▀
███▄▄███▀ ▄█▀█▄  ▀▀█▄ ▀██▀▀ ███████   ▄█▀█▄ ▄█▀█▄ ████▄ ▄█▀█▄ ████▄
███  ███▄ ██▄█▀ ▄█▀██  ██   ███▀███▄  ██▄█▀ ██▄█▀ ██ ██ ██▄█▀ ██ ▀▀
████████▀ ▀█▄▄▄ ▀█▄██  ██   ███  ▀███ ▀█▄▄▄ ▀█▄▄▄ ████▀ ▀█▄▄▄ ██
                                                  ██
                                                  ▀▀

"Keep your tasks in rhythm."
"""


def supports_color() -> bool:
	return (
		getattr(sys.stdout, 'isatty', lambda: False)()
		and not environ.get('NO_COLOR')
	)


def colorize_logo(logo: str) -> str:
	colors = (
		'\033[38;5;39m',
		'\033[38;5;45m',
		'\033[38;5;51m',
		'\033[38;5;87m',
		'\033[38;5;51m',
		'\033[38;5;45m',
		'\033[38;5;39m',
	)
	reset = '\033[0m'
	colorized_lines = []
	art_line = 0
	for line in logo.splitlines(keepends=True):
		if line.strip() and art_line < len(colors):
			newline = '\n' if line.endswith('\n') else ''
			colorized_lines.append(
				f'{colors[art_line]}{line[:-1] if newline else line}'
				f'{reset}{newline}',
			)
			art_line += 1
		else:
			colorized_lines.append(line)
	return ''.join(colorized_lines)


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
	if supports_color():
		logo = colorize_logo(LOGO)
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
