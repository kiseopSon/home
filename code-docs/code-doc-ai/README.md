# Code Doc AI v0.6 서버판

독립 데모 v0.6의 화면과 폴더 탐색 기능을 FastAPI에 연결한 로컬 실행판입니다.

## 요구 사항

- Python 3.11 이상 (`py --version` 또는 `python --version`으로 확인)
- Windows에서는 [python.org](https://www.python.org/downloads/) 설치본 또는 Microsoft Store의 Python을 쓰면 됩니다. 설치 시 **Add python.exe to PATH**를 켜 두는 것을 권장합니다.

의존성은 `requirements.txt`에만 있습니다.

| 패키지 | 용도 |
| --- | --- |
| FastAPI | HTTP API·정적 파일 서빙 |
| Uvicorn | ASGI 서버 |

## 설치

1. ZIP을 풀거나 이 저장소를 받은 뒤, `code-doc-ai` 폴더로 이동합니다.

```powershell
cd path\to\code-doc-ai
```

2. (권장) 가상환경을 만들고 활성화합니다. 전역 Python에 패키지를 섞지 않으려면 이 단계를 따르세요.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
```

PowerShell에서 스크립트 실행이 막히면, 현재 사용자에 한해 실행 정책을 허용한 뒤 다시 활성화합니다.

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\.venv\Scripts\Activate.ps1
```

3. 패키지를 설치합니다.

```powershell
py -m pip install -U pip
py -m pip install -r requirements.txt
```

macOS / Linux에서는 `py` 대신 `python` 또는 `python3`을 사용합니다.

```sh
python -m pip install -U pip
python -m pip install -r requirements.txt
```

## 실행

`code-doc-ai` 폴더에서(가상환경을 켰다면 활성화한 상태로) 서버를 띄웁니다.

```powershell
py -m uvicorn app:app --host 127.0.0.1 --port 8000
```

브라우저에서 <http://127.0.0.1:8000>을 엽니다. 기본 프로젝트는 동봉한 채용 관측소 샘플(`demo/`)입니다. 종료하려면 터미널에서 `Ctrl+C`를 누릅니다.

내 프로젝트를 서버에서 분석하려면 시작 전에 `PROJECT_ROOT`를 설정합니다. Windows PowerShell 예시입니다.

```powershell
$env:PROJECT_ROOT = 'C:\projects\my-project'
$env:DOC_ROOT = 'C:\projects\my-project-docs'
py -m uvicorn app:app --host 127.0.0.1 --port 8000
```

macOS / Linux:

```sh
export PROJECT_ROOT=/path/to/my-project
export DOC_ROOT=/path/to/my-project-docs
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

## 사용

- **서버 프로젝트**는 `PROJECT_ROOT` 폴더를 읽습니다. Python은 AST로, JavaScript 등은 선언 패턴으로 분석합니다. 파일별 Markdown과 버전 이력은 `DOC_ROOT`(기본값 `generated/`)에 저장합니다. 기존 서버판의 파일별 JSON 이력도 읽습니다. 프로젝트를 바꿀 때는 그 프로젝트 전용 `DOC_ROOT`를 지정하세요.
- **프로젝트 폴더 열기**는 브라우저에서 선택한 로컬 폴더를 분석합니다. 파일은 브라우저 안에서 읽으며, 그 문서 이력도 해당 브라우저에 저장합니다.
- **폴더 다시 읽기**는 현재 프로젝트를 다시 스캔합니다. 브라우저 로컬 폴더는 재선택합니다.
- **전체 분석**과 파일별 **README 갱신**은 문서 생성에 사용합니다. 파일을 선택하면 소스, 함수 목록, README, 변경 이력을 볼 수 있습니다. 화면의 Markdown을 복사하거나 내려받을 수 있습니다.
- **프로젝트 README 수동 갱신**은 기존 README 본문을 살리고 관리 표시 사이의 분석 섹션을 추가하거나 갱신합니다. 기존 README가 없으면 프로젝트를 열 때 자동 생성합니다. 서버에서 생성한 프로젝트 개요는 `DOC_ROOT/.code-doc-ai/README.md`에 저장되며, 원본 프로젝트 파일은 그대로 둡니다.

## 선택적 LLM 연동

기본값은 정적 분석입니다. 서버 프로젝트의 **파일별 README**를 모델로 생성하려면 실행 전 아래 환경변수를 설정합니다. 프로젝트 개요와 브라우저 로컬 폴더는 정적 분석을 사용합니다.

| 제공자 | 환경변수 |
| --- | --- |
| Ollama | `LLM_PROVIDER=ollama`, `OLLAMA_URL=http://localhost:11434`, `LLM_MODEL=설치된 모델명` |
| OpenAI | `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, `LLM_MODEL=사용할 모델명` |

OpenAI를 설정한 상태에서 서버 파일 문서를 생성하면 해당 소스가 OpenAI API로 전송됩니다. 앱은 인증이 없는 단일 사용자용이므로 로컬 주소에 바인딩해서 실행합니다.
