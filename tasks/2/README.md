# setup.py 보완 및 설치·테스트 기본 워크플로 추가

## 이슈 및 작업 정보

- 원본: [GitHub 이슈 #2](https://github.com/yong5eon/BeatKeeper/issues/2)
- 작업 키: `2`, 유형: 미확정
- 작업 브랜치: `task/2`, 베이스 및 병합 대상: `master`
- 지식 경로: `stack/`
- 상태: 완료 (GitHub Actions 및 실제 배포 미실행)
- 시작 기록: [작업](tasks/1796056927612.md), [근거](context/1796056927612.md)
- 조사 기록: [작업](tasks/1796056985133.md), [근거](context/1796056985133.md)
- [요구사항](REQUIREMENTS.md), [계획](PLAN.md)
- 구현 기록: [구현](implements/1796057117703.md), [근거](context/1796057117703.md)
- 형식 재작업: [구현](implements/1796057208668.md), [근거](context/1796057178269.md)
- 최종 검증: [인수 검증](checks/1796058032522.md)
- 최신 구현·리뷰: [구현](implements/1796058032522.md), [작업](tasks/1796058032522.md)
- 종합: [구현](IMPLEMENTS.md), [작업](TASKS.md), [변경 로그](CHANGELOG.md), [변경 적용 요청](CR.md)

## 목표

`setup.py`를 보완하고 GitHub Actions에서 패키지 설치와 테스트를 실행하는 기본 워크플로를 추가합니다.

## 현재 상태

- PR #1의 작업 브랜치에는 `setuptools` 기반 `setup.py`가 있으며 `BeatKeeper` 패키지를 `src`에 연결하고 Python 3.10 이상을 요구합니다.
- 현재 작업 브랜치에는 GitHub Actions 워크플로가 없습니다.
- README에는 editable 설치와 `unittest` 실행 방법이 안내되어 있습니다.

## 요구사항

- 사용자가 옮겨올 기본 파일을 확인하고 이를 바탕으로 기존 `setup.py`를 추가·보완합니다.
- 설치와 테스트를 실행하는 GitHub Actions 기본 워크플로를 추가합니다.
- 기존 패키지 매핑과 Python 지원 조건을 유지합니다.

## 인수 기준

- 프로젝트 루트에서 `python -m pip install --editable .`로 설치할 수 있습니다.
- GitHub Actions에서 설치 후 `python -m unittest discover -s tests -v`를 실행합니다.
- 설치 또는 테스트가 실패하면 워크플로가 실패로 표시됩니다.

## 작업 중 확인

- 사용자가 옮겨올 기본 파일의 내용과 반영 범위
- 워크플로의 실행 시점과 실행 환경

패키지 배포는 이번 범위에 포함하지 않습니다.

## 추가 사용자 요청

woodaeri에서 가져온 `setup.py`와 `.github/workflows` 샘플을 이 프로젝트에 맞게 수정합니다.

CI는 pull request와 `master` push에서 Ubuntu 및 Python 3.10, 3.12, 3.13, 3.14로 실행합니다.

가져온 `setup.py`의 형식 자체를 사용해야 합니다. 기존 형식으로 되돌리는 것은 요청 의도와 다릅니다.

가져온 CI의 릴리스·배포 기능도 유지하고 BeatKeeper에 맞게 수정합니다. 이는 원본 이슈의 배포 제외 조건을 변경한 후속 결정입니다.

첫 릴리스는 원본 로직을 유지합니다. 버전 태그가 없으면 자동 배포를 건너뛰며, 최초 버전 태그는 별도로 준비합니다.

`MANIFEST.in`은 사용하지 않으며 작업 기록은 사용자가 직접 제거합니다.
