# 개발직군 채용 관측소 서버 실행

이 패키지는 Sites 소스 커밋 `8a80c6f`의 화면과 업무 로직을 포함합니다. Node.js 24에서 HTTP 서버를 실행하며 SQLite 파일을 자동으로 생성합니다.

## 실행

압축을 풀고 폴더 안에서 `.env.example`을 `.env`로 복사하세요. `ADMIN_PASSWORD`에 16자 이상의 고유한 비밀번호를 입력하세요. 기본 로그인 이름은 `admin`입니다.

- Linux 및 macOS에서는 `cp .env.example .env`를 실행합니다.
- Windows PowerShell에서는 `Copy-Item .env.example .env`를 실행합니다.

### Node.js 24

```bash
npm ci --ignore-scripts --omit=optional
npm start
```

빌드된 화면과 서버 코드가 포함돼 있습니다. 소스를 수정했다면 `npm run build`를 실행한 후 서버를 다시 시작하세요.

### Docker Compose

```bash
docker compose up --build -d
docker compose logs -f observatory
```

브라우저에서 [http://localhost:8787](http://localhost:8787)을 열고 `.env`에 설정한 사용자 이름과 비밀번호로 로그인하세요. 서버가 다른 컴퓨터에 있다면 SSH 포트 포워딩으로 같은 주소를 열 수 있습니다.

```bash
ssh -L 8787:127.0.0.1:8787 사용자@서버주소
```

실제 브라우저 접속 IP로 가공 조회를 제한하려면 Node.js를 서버에 직접 실행하고 같은 호스트의 HTTPS 리버스 프록시에서 연결하세요. `PUBLIC_ORIGIN`에 주소(예를 들어 `https://jobs.example.com`)를 설정하고 `TRUST_LOOPBACK_PROXY=true`를 켜세요. 프록시는 요청의 `X-Real-IP`를 실제 접속 IP로 덮어써야 합니다. SSH 포워딩과 기본 Compose 구성의 IP 승인은 서버에 보이는 연결 주소(루프백 또는 Docker 게이트웨이)를 기준으로 합니다.

## 원천 연결과 정시 가공

| 변수 | 입력 |
| --- | --- |
| `SARAMIN_API_KEY` | 승인된 사람인 API 키 |
| `JOBKOREA_API_URL` | 잡코리아에서 발급한 HTTPS XML API 주소 |
| `SARAMIN_CRAWL_ENABLED` | 수집이 허용된 경우 `true` |
| `JOBKOREA_CRAWL_ENABLED` | 수집이 허용된 경우 `true` |
| `OPENAI_API_KEY` | 이미지 AI 분석과 이력서 AI 보조 기능에 사용하는 키 |
| `APPROVED_IPS` | 승인 IP를 쉼표로 구분. 설정 화면에서도 IP 승인·해제 가능 |
| `HOURLY_COLLECTION` | 서버가 켜져 있는 동안 매시 정각 수집과 가공. 끄려면 `false` |
| `COLLECT_TOKEN` | 외부 자동화의 `POST /api/collect` 호출에 사용할 선택적 Bearer 토큰. 이 경로는 원천 수집을 실행합니다. |

API 설정을 우선 사용합니다. 크롤링을 사용하는 원천은 `robots.txt`를 확인합니다. 실제 원천 키를 입력하기 전에는 대시보드의 데모 수집으로 흐름을 확인할 수 있습니다. 정시 작업의 원천별 수집·저장 수와 가공 결과는 서버 로그에 기록됩니다.

일반 JPG OCR은 브라우저에서 실행됩니다. 현재 OCR 엔진의 모델 및 언어 데이터 로딩에는 외부 CDN 연결이 필요합니다. 실제 지원은 원천 사이트의 공식 지원 화면에서 제출하고 접수 및 상태를 기록합니다.

## 데이터 보관

직접 실행할 때 기본 DB 파일은 `data/observatory.sqlite`입니다. Docker Compose에서는 `observatory-data` 명명 볼륨에 저장합니다. 기존 Sites의 공고, 이력서, 지원 이력, 승인 IP와 비밀키는 ZIP에 포함하지 않았으므로 처음 실행하면 빈 데이터베이스가 생성됩니다.
