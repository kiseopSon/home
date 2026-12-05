# Home Drive

지정한 집 PC 폴더를 웹에서 탐색하고 파일을 주고받는 개인 저장소입니다. 승인된 IP에서 도메인을 열면 파일 탐색기가 바로 표시됩니다. 초기 승인 목록은 비어 있으며 그 밖의 연결에는 HTTP 403 접속 불가 화면이 표시됩니다.

Windows와 Linux에서 로컬 실행을 지원합니다. 외부 HTTPS 공개에는 Caddy 2가 필요합니다.

## 설치 환경

- Windows 10/11 또는 Linux PC
- Python 3.10 이상(3.11 권장), SQLite FTS5 trigram이 포함된 Python SQLite
- Python 3.10에서는 `py -m pip install -r requirements.txt`로 `tomli`를 설치합니다. 3.11 이상은 표준 라이브러리만으로 실행됩니다.
- 파일을 저장할 로컬 폴더. 저장소·앱·상태 DB는 서로 다른 경로여야 합니다. 같은 볼륨 안에서 이름 바꾸기(rename)가 되는 파일 시스템을 사용하세요. Windows NTFS, Linux ext4/XFS 등이 해당합니다.
- 외부에서 바로 연결할 때는 공인 IP, 도메인, 공유기 포트포워딩 권한과 Caddy 2가 필요합니다.

아래 명령으로 Python과 검색 기능을 확인합니다.

Windows PowerShell:

```powershell
py -3 -c "import sqlite3; db=sqlite3.connect(':memory:'); db.execute(\"CREATE VIRTUAL TABLE test USING fts5(name, tokenize='trigram')\"); print(sqlite3.sqlite_version)"
```

Linux:

```bash
python3 -c "import sqlite3; db=sqlite3.connect(':memory:'); db.execute(\"CREATE VIRTUAL TABLE test USING fts5(name, tokenize='trigram')\"); print(sqlite3.sqlite_version)"
```

## 미리보기 도구 설치

PDF와 Office 페이지는 Poppler로 이미지로 표시합니다. Office 파일은 LibreOffice로 임시 PDF를 만들고, Markdown은 Pandoc으로 HTML 문서를 만듭니다. 미리보기 도구는 선택 사항이며, 없어도 탐색·업로드·다운로드는 동작합니다.

### Windows

도구를 PATH에 넣고 `pdfinfo`, `pdftoppm`, `soffice` 또는 `libreoffice`, `pandoc`, `ffmpeg`, `ffprobe`가 실행되는지 확인하세요.

예시 (winget / 수동 설치):

- Poppler: [poppler for Windows](https://github.com/oschwartz10612/poppler-windows/releases) 등을 풀어 `Library\bin`을 PATH에 추가
- LibreOffice: [공식 설치 프로그램](https://www.libreoffice.org/download/download/)
- Pandoc: `winget install --id JohnMacFarlane.Pandoc`
- FFmpeg: `winget install --id Gyan.FFmpeg` (동영상 변환에는 `libx264` 필요)

### Linux (Ubuntu/Debian)

```bash
sudo apt install poppler-utils poppler-data libreoffice-writer libreoffice-calc libreoffice-impress pandoc fonts-noto-cjk ffmpeg
```

Rocky Linux 등 다른 배포판에서는 사용 중인 저장소에서 같은 도구를 설치하세요. PDF에 글꼴이 포함되지 않은 경우 한글 CMap 데이터와 Noto CJK KR 글꼴을 사용합니다. Linux에서는 `fc-list :lang=ko family`로 한글 글꼴을 확인할 수 있습니다. PDF 자체에 잘못 저장된 글자나 누락된 글자는 미리보기에서 복원할 수 없습니다. MS 문서에 사용된 글꼴이 서버에 설치되어 있으면 원본에 더 가까운 모양으로 표시됩니다.

## 설정 및 실행

### Windows (예: 저장소를 `G:\study`로)

1. 공유할 폴더를 만듭니다. 앱 폴더와 상태 DB는 이 폴더 밖에 둡니다.

```powershell
New-Item -ItemType Directory -Force -Path 'G:\study'
```

2. 압축을 풀고 `Home-Drive-v15` 폴더로 이동합니다.

```powershell
cd path\to\Home-Drive-v15
py -m pip install -r requirements.txt
```

3. 예시 도메인과 저장 경로를 실제 값으로 바꿔 설정을 생성합니다. 상태 폴더 기본값은 `%LOCALAPPDATA%\home-drive`입니다.

```powershell
py -3 deploy\setup.py drive.example.com G:\study
py -3 server.py
```

4. 집 PC 브라우저에서 <http://127.0.0.1:8766/> 관리자 화면을 엽니다. 로컬에서만 쓰면 여기까지로 충분합니다.

5. 외부에서 도메인으로 열려면 DNS **A 레코드**를 집의 공인 IPv4로 지정하고, 공유기에서 **TCP 80·443**을 Caddy가 실행되는 PC로 전달합니다. Cloudflare DNS를 쓴다면 **DNS only**를 선택합니다. 생성된 `Caddyfile`을 Caddy에 적용한 뒤, 외부에서 접속 불가 화면에 보이는 IP를 관리자 화면에서 승인합니다.

상태 경로를 직접 지정하려면 `--state`를 사용합니다.

```powershell
py -3 deploy\setup.py drive.example.com G:\study --state "$env:LOCALAPPDATA\home-drive"
```

이미 `config.toml` 또는 `Caddyfile`이 있으면 setup은 거부합니다. 경로만 바꾸려면 `config.toml`의 `storage_root`를 편집한 뒤 서버를 다시 시작하세요.

### Linux

1. 압축을 풀고 터미널에서 앱 폴더로 이동합니다.
2. 예시 도메인과 저장 경로를 실제 값으로 바꿔 설정을 생성합니다. 저장 경로에는 공유할 폴더만 지정합니다. 프로그램과 상태 DB는 공유 폴더 밖에 둡니다.

   ```bash
   python3 deploy/setup.py drive.example.com /mnt/storage/shared
   python3 server.py
   ```

3. 도메인 DNS의 **A 레코드**를 집의 공인 IPv4로 지정합니다. IPv6로도 열 때는 실제로 외부 연결을 받는 주소의 **AAAA 레코드**와 IPv6 방화벽을 함께 설정합니다. Cloudflare DNS를 사용한다면 이 구성에서는 **DNS only**를 선택합니다. 공유기에서 **TCP 80과 443**을 Caddy가 실행되는 PC로 전달하고 OS 방화벽에서도 기본 웹 포트를 허용합니다. 집 공인 IP가 바뀌면 DNS 주소도 갱신해야 합니다.
4. 생성된 `Caddyfile`을 Caddy에 적용합니다. Linux 패키지의 기본 systemd 서비스에 독립 사이트로 설치하는 예시입니다. 기존 Caddy 설정이 있다면 생성된 도메인 블록을 기존 설정에 추가하세요.

   ```bash
   sudo install -o root -g caddy -m 0640 Caddyfile /etc/caddy/Caddyfile
   sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
   sudo systemctl enable --now caddy
   sudo systemctl reload caddy
   ```

5. 외부에서 도메인을 열면 접속 불가 화면에 Caddy가 확인한 IP가 표시됩니다. 집 PC에서 **http://127.0.0.1:8766/** 를 열고 표시된 IP를 승인하세요. 외부에서 다시 새로고침하면 바로 접속됩니다. 집 안에서 공인 도메인 연결이 안 되면 휴대폰의 Wi-Fi를 끄고 이동통신망에서 첫 접속을 확인할 수 있습니다.

공유기 WAN 주소가 인터넷의 공인 IP와 다르거나 CGNAT 환경이면 직접 포트포워딩이 되지 않을 수 있습니다. 이 경우 공인 IP를 신청하거나 VPN 또는 터널에 맞게 배포 구성을 조정해야 합니다. 제공 구성은 Caddy가 방문자와 직접 연결되어 실제 접속 IP를 확인하는 방식입니다. 두 내부 포트 `8765`, `8766`은 루프백에만 바인딩하며, 관리자 포트는 Caddy에 연결하지 않습니다.

### 재부팅 후 자동 시작

**Windows:** 작업 스케줄러에 로그온 시 실행 작업을 만들거나, 시작 폴더에 `server.py`를 실행하는 바로 가기를 둡니다. 작업 예시는 다음과 같습니다.

```powershell
py -3 "C:\path\to\Home-Drive-v15\server.py"
```

작업의 시작 위치(Start in)는 앱 폴더로 지정하세요.

**Linux:** 프로젝트를 `~/home-drive`에 두고 다음을 실행합니다. 다른 위치에 설치했다면 서비스의 `WorkingDirectory`와 `ExecStart`를 실제 경로로 바꿉니다. 위에서 수동으로 서버를 시작했다면 먼저 종료하세요.

```bash
mkdir -p ~/.config/systemd/user
install -m 0644 deploy/home-drive.service ~/.config/systemd/user/home-drive.service
systemctl --user daemon-reload
systemctl --user enable --now home-drive
sudo loginctl enable-linger "$USER"
```

## 사용과 동작

- **승인과 해제**는 관리자 화면에서 IPv4 또는 IPv6 주소 1개 단위로 처리합니다. 같은 공인 IP를 공유하는 기기는 같은 접근 권한을 받습니다. 접속 IP가 바뀌면 새 IP를 다시 승인하세요. 승인 해제는 이후 요청부터 적용됩니다.
- **업로드**는 현재 폴더에 저장되며 여러 파일을 선택하거나 끌어다 놓을 수 있습니다. 브라우저에서 진행률을 표시하고, 같은 이름이 있으면 중복 오류를 표시합니다. 기본 한도는 파일당 20 GiB이며 `config.toml`에서 바꿀 수 있습니다. 대상 파일 시스템에도 별도 파일 크기 제한이 있을 수 있습니다.
- **검색**은 파일 및 폴더의 이름과 상대 경로를 대상으로 합니다. SQLite FTS5 trigram으로 3글자 이상을 색인 검색하고, 1~2글자도 입력할 수 있습니다. PDF·문서 내부의 텍스트는 검색 범위에 포함되지 않습니다.
- **색인**은 웹에서 업로드하거나 폴더를 만들면 즉시 갱신됩니다. 저장소 폴더를 PC에서 직접 변경한 경우 기본 5분마다 반영되며 관리자 화면에서 즉시 스캔을 요청할 수 있습니다.
- `state_directory`에는 검색 색인과 승인 목록이 들어 있습니다. 파일 원본은 `storage_root`에 보관됩니다. 승인 목록도 보존하려면 앱을 종료한 뒤 상태 폴더를 함께 백업하세요.

## 임시 업로드와 집 PC 승인

파일을 올리면 먼저 **임시**로 저장합니다. 같은 브라우저에서는 새로고침이나 서버 재시작 후에도 올린 파일이 보이며, 미리보기와 다운로드를 쓸 수 있습니다. 다른 브라우저에서는 승인 전에 볼 수 없습니다. 임시 목록을 찾는 데 사용하는 쿠키를 삭제하면 업로드한 브라우저가 임시 파일을 다시 찾을 수 없습니다.

집 PC에서 `http://127.0.0.1:8766/admin/`을 열고 **임시 업로드 승인**에서 원본을 확인한 뒤 **정식 등록**을 누릅니다. 승인한 파일만 공유 폴더에 표시됩니다. 같은 이름이 이미 있으면 기존 파일을 덮어쓰지 않으며 임시 항목은 유지됩니다. ZIP을 풀어서 올리도록 선택한 경우 승인 시 압축을 풉니다.

## 휴지통

파일과 폴더의 **삭제** 버튼을 누르고 확인하면 휴지통으로 이동합니다. 폴더를 삭제하거나 복원할 때는 하위 파일과 폴더도 함께 이동합니다. **휴지통** 버튼에서 원래 위치와 영구 삭제 예정일을 보고 복원할 수 있습니다. 복원 위치에 같은 이름의 파일이 있으면 덮어쓰지 않습니다.

휴지통은 공유 폴더 안의 숨김 폴더에 보관되며 서버를 재시작해도 유지됩니다. 20일이 지난 파일은 서버가 자동으로 정리합니다. 서버가 꺼져 있었으면 다시 시작할 때 정리합니다.

## 자동 ZIP 다운로드

100 MB(100,000,000바이트)를 초과하는 파일을 내려받으면 서버에서 내려보내면서 압축합니다. 예를 들어 `동영상.mp4`는 `동영상.mp4.zip`으로 내려받고 ZIP 안에는 `동영상.mp4`가 들어 있습니다. 이미 ZIP인 파일과 100 MB 이하 파일은 그대로 내려받습니다. 원본 그대로 내려받는 경우 HTTP 범위 요청을 지원합니다. 다운로드할 때 즉석에서 생성하는 ZIP은 중간부터 이어받을 수 없습니다.

## ZIP 업로드

ZIP 파일을 선택하거나 파일 목록에 끌어 놓으면 파일마다 저장 방식을 선택할 수 있습니다.

- **ZIP 그대로 저장**은 현재 폴더에 원본 ZIP을 업로드합니다.
- **압축 풀어서 저장**은 현재 폴더에 ZIP 이름에서 확장자를 뺀 폴더를 만들고 내부 파일과 하위 폴더를 저장합니다. 예를 들어 `사진.zip`은 `사진/`으로 저장됩니다.
- **취소**하면 해당 파일을 전송하지 않습니다.

같은 이름의 폴더가 있으면 원본을 덮어쓰지 않고 업로드 오류를 표시합니다. 정상적으로 압축을 모두 푼 뒤 저장소에 폴더를 표시합니다. 압축 해제는 최종 크기가 서버의 파일 업로드 한도 이내이면서 파일과 폴더 합계가 10,000개 이하인 ZIP을 지원합니다. 암호가 걸린 ZIP은 그대로 저장할 수 있습니다.

## 메인 검색과 미리보기

메인 화면의 검색창에서 공유 폴더 전체의 파일 이름과 상대 경로를 검색할 수 있습니다. 파일이나 폴더 **이름**을 누르면 오른쪽에 뷰어가 열립니다. 폴더를 현재 위치로 열려면 뷰어에서 **폴더 열기**를 누르세요.

| 대상 | 미리보기 |
| --- | --- |
| 폴더 | 바로 아래 항목을 보여줍니다. 하위 폴더와 파일을 같은 뷰어에서 열거나 해당 폴더로 이동할 수 있습니다. |
| PDF | 브라우저 내장 PDF 뷰어 없이 페이지 이동, 번호 입력, 확대를 지원합니다. |
| Word | DOC, DOCX, DOCM, DOT, DOTX, DOTM, RTF 문서의 페이지를 표시합니다. |
| Excel | XLS, XLSX, XLSM, XLSB, XLT, XLTX, XLTM 통합문서의 시트 전체를 표시합니다. 큰 시트에서는 확대를 사용할 수 있습니다. |
| PowerPoint | PPT, PPTX, PPTM, PPS, PPSX, PPSM, POT, POTX, POTM 슬라이드를 표시합니다. |
| ODT, ODS, ODP | 페이지 또는 시트를 표시합니다. |
| MD, MARKDOWN | 제목, 목록, 체크리스트, 표, 인용문, 코드가 들어간 HTML 문서로 표시합니다. HTML 원문은 문자로 표시되며, 문서의 외부 이미지는 불러오지 않습니다. |
| HWPX, TXT, CSV, TSV, LOG, JSON | 텍스트를 표시합니다. |
| 동영상 | MP4, AVI, MOV, MKV, WebM, WMV, FLV, MPEG, TS, MTS, 3GP, OGV 등. 모달에서 재생, 일시 정지, 탐색이 가능합니다. |
| 이미지 | JPG, JPEG, JPE, PNG, APNG, GIF, WebP, BMP, AVIF, ICO를 미리보기 창에서 원본 비율로 표시합니다. 확대·축소와 화면 맞춤을 지원합니다. |
| 기타 파일 | 다운로드할 수 있습니다. |

Office 미리보기 파일 크기 한도는 32 MiB, Markdown은 8 MiB입니다. Office는 변환 후 정적 화면으로 표시하며 전환 애니메이션이나 VBA는 재생되지 않습니다. 암호로 보호된 문서는 원본을 다운로드해 열 수 있습니다. 미리보기 과정에서 원본 파일을 수정하지 않습니다.

### 동영상 미리보기

H.264와 AAC를 사용하는 호환 MP4는 원본을 바로 재생합니다. 그 밖의 영상은 서버에서 최대 720p의 H.264/AAC MP4로 변환합니다. 영상 길이와 PC 성능에 따라 첫 변환에 시간이 걸리며, 준비가 끝나면 미리보기에서 재생할 수 있습니다. 변환된 복사본은 서버 프로세스가 실행되는 동안 임시 캐시에 두며 원본은 그대로 보관합니다. 변환 결과가 1 GiB 한도를 넘거나 30분 안에 완료되지 않으면 원본을 다운로드해 재생할 수 있습니다.

### 사이트 안의 IP 관리 메뉴

첫 승인이나 복구는 집 PC의 `http://127.0.0.1:8766/admin/`에서 진행할 수 있습니다. 집 PC 브라우저가 도메인을 통해 Caddy에 루프백 주소로 연결하고 그 주소도 승인된 경우, PC의 메인 메뉴에 **IP 관리**가 표시됩니다. 휴대폰 화면에는 이 메뉴가 표시되지 않습니다. 이 메뉴는 같은 도메인의 `/admin/`으로 연결됩니다. 외부에서 승인받은 IP는 파일을 이용할 수 있으며 관리자 페이지 요청은 403으로 제한됩니다.

집 PC 브라우저에서 도메인으로 접속할 때 공유기의 공인 주소를 돌아 들어오는 경우에는 공인 쪽 연결로 보일 수 있습니다. 직접 접속 배포에서 같은 도메인의 관리자 메뉴를 사용하려면 집 PC의 hosts 파일에서 실제 서비스 도메인을 `127.0.0.1`로 지정한 뒤 관리자 화면에서 `127.0.0.1`을 승인하세요. 브라우저가 계속 외부 주소로 연결되는 경우 루프백 관리자 주소를 사용할 수 있습니다.

### 기존 설치 업데이트

실행 중인 앱을 종료하고 새 패키지의 `server.py`, `preview.py`, `renderers.py`, `videos.py`, `archives.py`, `trash.py`, `uploads.py`, `fsops.py`, `deploy/pdf-fonts.conf`, `web/`을 기존 앱 폴더에 복사합니다. 위 미리보기 도구를 설치한 뒤 앱을 다시 시작합니다. 기존 `config.toml`, `Caddyfile`, 공유 폴더, 상태 폴더를 그대로 사용합니다.
