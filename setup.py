from pathlib import Path

from setuptools import setup


PACKAGE = "BeatKeeper"
SOURCE = "src"


setup(
	name=PACKAGE,
	version="0.1.0",
	description="표준 라이브러리만 사용하는 로컬 시간 cron 스케줄링 워커",
	long_description=Path("README.md").read_text(encoding="utf-8"),
	long_description_content_type="text/markdown",
	packages=[PACKAGE],
	package_dir={PACKAGE: SOURCE},
	python_requires=">=3.10",
)
