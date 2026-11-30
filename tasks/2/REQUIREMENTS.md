# 요구사항

## 목적과 범위

가져온 샘플을 BeatKeeper의 기존 패키지 계약에 맞추고 설치·테스트와 릴리스·배포 자동화를 구성합니다. 후속 사용자 결정으로 이슈 원문의 배포 제외를 변경했습니다.

## 제약

- 가져온 `setup.py`의 패키지 구성과 `VersionedDistribution` 형식을 기반으로 수정합니다.
- `BeatKeeper` 패키지를 `src`에 연결하고 Python 3.10 이상을 유지합니다.
- 런타임은 표준 라이브러리만 사용합니다.
- CI는 pull request와 `master` push에서 Ubuntu의 Python 3.10, 3.12, 3.13, 3.14로 실행합니다.
- 가져온 CI의 릴리스 계획, 빌드·검증, PyPI 및 GitHub Release 배포 흐름을 보존하고 BeatKeeper에 맞춥니다.
- 기존 버전 태그가 없으면 원본과 같이 자동 배포를 건너뜁니다.
- `MANIFEST.in`은 사용하지 않습니다. 작업 기록 정리는 사용자가 직접 수행합니다.

## 인수 기준

- AC-001: 프로젝트 루트에서 `python -m pip install --editable .`가 성공합니다.
- AC-002: 설치한 패키지의 `BeatKeeper` 공개 API를 가져올 수 있습니다.
- AC-003: CI가 지정된 이벤트와 환경에서 설치 후 `python -m unittest discover -s tests -v`를 실행합니다.
- AC-004: 설치 또는 테스트 실패 시 CI 작업이 실패합니다.
- AC-005: 릴리스 계획과 배포 준비는 BeatKeeper 패키지에 적용되며 기존 실패 전파·중복 업로드 방지 동작을 유지합니다.
