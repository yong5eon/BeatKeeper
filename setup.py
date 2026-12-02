# -*- coding: utf-8 -*-

from pathlib import Path

from setuptools import (
	Distribution,
	find_namespace_packages,
	setup,
)


PACKAGE = "BeatKeeper"
SOURCE = "src"
EXTRAS = {
}
PACKAGES = [PACKAGE]
PACKAGE_DIR = {PACKAGE: SOURCE}

for package in find_namespace_packages(SOURCE):
	qualified = "{}.{}".format(
		PACKAGE,
		package,
	)
	PACKAGES.append(qualified)
	PACKAGE_DIR[qualified] = "{}/{}".format(
		SOURCE,
		package.replace(
			".",
			"/",
		),
	)


class VersionedDistribution(Distribution):
	def finalize_options(self) -> None:
		super().finalize_options()
		from setuptools_scm import get_version

		version: str = get_version(
			dist_name=PACKAGE,
			tag_regex=r"^v?(?P<version>[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:(?:rc|\.post)[0-9]+)?)$",
			# changes/<SHA> 태그는 버전 태그로 사용하지 않습니다.
			git_describe_command=[
				"git",
				"describe",
				"--dirty",
				"--tags",
				"--long",
				"--match",
				"[0-9]*.[0-9]*",
				"--match",
				"v[0-9]*.[0-9]*",
			],
		)
		self.metadata.version = version
		return


setup(
	name=PACKAGE,
	setup_requires=[
		"setuptools>=77",
		"setuptools-scm>=8,<10",
		"wheel",
	],
	distclass=VersionedDistribution,
	description="표준 라이브러리만 사용하는 로컬 시간 cron 스케줄링 워커",
	long_description=Path("README.md").read_text(encoding="utf-8"),
	long_description_content_type="text/markdown",
	author="Heo Yongseon",
	url="https://github.com/yong5eon/BeatKeeper",
	project_urls={
		"Source": "https://github.com/yong5eon/BeatKeeper",
		"Issues": "https://github.com/yong5eon/BeatKeeper/issues",
	},
	extras_require=EXTRAS,
	install_requires=[],
	packages=PACKAGES,
	package_dir=PACKAGE_DIR,
	include_package_data=False,
	package_data={
		"BeatKeeper.Extensions": ["Status.html"],
	},
	classifiers=[
		"Programming Language :: Python :: 3.10",
		"Programming Language :: Python :: 3.12",
		"Programming Language :: Python :: 3.13",
		"Programming Language :: Python :: 3.14",
	],
	python_requires=">=3.10",
)
