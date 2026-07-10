**언어:** 한국어 | [English](docs/en-US/README.md) | [日本語](docs/ja-JP/README.md) | [简体中文](docs/zh-CN/README.md) | [ภาษาไทย](docs/th-TH/README.md)

# channel-faqtory

FAQ 관련 URL 하나로 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 자동 생성하는 Claude Code / Codex 겸용 플러그인입니다.

## 기능 한눈에 보기

| 스킬 | 무엇을 만드는가 |
|---|---|
| `faqtory` | FAQ 페이지 URL → 채널톡 FAQ 일괄 등록 엑셀 |
| `faqtory-audio` | 고객 상담 통화 녹음 zip → 채널톡 FAQ 일괄 등록 엑셀 |
| `faqtory-docs` | 상담 매뉴얼 이미지/PDF(폴더 또는 zip) → 채널톡 FAQ 일괄 등록 엑셀 |
| `channel-campaign` | 자연어 요청 → 채널톡 마케팅 캠페인 설정안 Markdown |
| `channel-workflow` | 자연어 시나리오 → 채널톡 상담 자동화 워크플로우 설정안 Markdown |
| `channel-develop` | 채널톡 위젯 설치·연동 자동화 + Open API 연동 코드 작성 |

## 설치

### 공개 GitHub 마켓플레이스에서 설치 (권장)

**Claude Code**

```shell
/plugin marketplace add yujung7768903/channel-faqtory
/plugin install channel-faqtory@channel-faqtory
```

업데이트:
```shell
claude plugin marketplace update
```

삭제:
```shell
/plugin uninstall channel-faqtory@channel-faqtory
```

**Codex**

```shell
codex plugin marketplace add https://github.com/yujung7768903/channel-faqtory --ref main
codex plugin add channel-faqtory@channel-faqtory
```

이 방식은 `/Users/...` 같은 Mac 로컬 경로를 사용하지 않습니다. 터미널에서 한 번 등록하면 Codex 앱도 같은 마켓플레이스와 설치 상태를 사용합니다. 설치 후 Codex 앱에서 새 대화를 시작하세요.

업데이트:
```shell
codex plugin marketplace upgrade channel-faqtory
```

삭제:
```shell
codex plugin remove channel-faqtory@channel-faqtory
```

> GitHub main에 새 커밋이 올라가도 자동으로 갱신되지 않습니다 — 마켓플레이스는 pull 방식이라, 최신 버전을 받으려면 위 업데이트 명령을 직접 실행해야 합니다.

### 요구사항

마켓플레이스 설치는 플러그인 코드를 로컬 캐시 디렉터리에 받아두므로, 그 안의 `requirements.txt`를 찾아 설치하면 됩니다(별도 클론 불필요).

**Claude Code**

```bash
PLUGIN_ROOT=$(ls -dt "$HOME/.claude/plugins/cache"/*/channel-faqtory/*/ 2>/dev/null | head -1)
python3 -m pip install -r "$PLUGIN_ROOT/requirements.txt"
python3 -m playwright install chromium
```

**Codex**

```bash
PLUGIN_ROOT=$(ls -dt "$HOME/.codex/plugins/cache"/*/channel-faqtory/*/ 2>/dev/null | head -1)
python3 -m pip install -r "$PLUGIN_ROOT/requirements.txt"
python3 -m playwright install chromium
```

`channel-develop` 전용:

```bash
node -v
```

없으면 OS에 맞게 설치하세요:

| OS | 설치 명령 |
|---|---|
| macOS (Homebrew) | `brew install node` |
| Windows (winget) | `winget install OpenJS.NodeJS.LTS` |
| Linux (Debian/Ubuntu, apt) | `sudo apt install nodejs npm` |
| 그 외 | [nodejs.org](https://nodejs.org)에서 설치 파일 다운로드 |

### 코드를 직접 다운로드해서 로컬에서 실행

```shell
git clone https://github.com/yujung7768903/channel-faqtory.git
cd channel-faqtory
python3 -m pip install -r src/requirements.txt
python3 -m playwright install chromium
```

#### Claude code
```shell
/plugin marketplace add /path/to/channel-faqtory
/plugin install channel-faqtory@channel-faqtory
```

#### Codex
```shell
codex plugin marketplace add /path/to/channel-faqtory
codex plugin add channel-faqtory@channel-faqtory
```

설치 후에는 별도 경로 설정 없이 바로 아래처럼 요청하면 됩니다.

## 사용법

### FAQ 엑셀 생성 (`faqtory`)

플러그인 설치 후, FAQ 페이지 URL 하나로 채널톡 FAQ 일괄 등록 엑셀을 생성합니다. Codex는 동일한 `src/skills/faqtory` 스킬을 참조합니다.

| 케이스 | 요청 예시 |
|---|---|
| Claude Code 슬래시 명령 | `/faqtory <url>` |
| codex 명령 | `@Channel-FAQtory https://verishshop.com/pages/frequently-asked-questions` |
| 자연어 요청 (Claude Code / Codex 공통) | "이 URL로 채널톡 FAQ 엑셀 만들어줘: `<url>`" |

### 음성 녹음 FAQ 추출 (`faqtory-audio`)

고객 상담 통화 녹음을 모은 zip 파일로도 FAQ 엑셀을 만들 수 있습니다. 로컬 전사이므로 API 호출 비용/횟수 제한이 없습니다.

| 케이스 | 요청 예시 |
|---|---|
| 기본 (목표 시간 미지정 — 시작 전 한 번 질문받음, 기본 30분) | "이 zip 파일로 채널톡 FAQ 엑셀 만들어줘: `<zip 경로>`" |
| 목표 처리 시간을 미리 지정 (10분/20분/30분) | "이 zip 파일로 FAQ 엑셀 만들어줘, 10분 안에: `<zip 경로>`" |

목표 시간을 넘는 통화는 처리하지 않고 건너뛰므로, 전부 처리하려면 더 긴 시간으로 다시 요청하세요. 처리 시간은 통화 길이와 CPU 성능에 비례하며, 더 정확한 모델을 쓰려면 `--model-size medium` 등으로 오버라이드할 수 있습니다.

### 문서 기반 FAQ 추출 (`faqtory-docs`)

고객 상담 매뉴얼을 촬영/스캔한 이미지나 PDF(폴더 또는 zip 경로)로도 FAQ 엑셀을 만들 수 있습니다. OCR을 쓰지 않고 이미지/PDF를 Read 도구로 직접 시각적으로 읽어 FAQ를 추출합니다.

| 케이스 | 요청 예시 |
|---|---|
| 기본 요청 | "이 폴더로 채널톡 FAQ 엑셀 만들어줘: `<폴더 또는 zip 경로>`" |

추출을 시작하기 전 "읽은 내용을 텍스트 파일로 남기고 참고한 문서 위치를 표시할지" 한 번 질문받습니다(기본값: 아니요, 그냥 진행).

### 캠페인 설정안 생성 (`channel-campaign`)

자연어 요청 한 문장으로 채널톡 마케팅 캠페인 설정안을 만듭니다. 실제 캠페인을 생성/발송하지 않으며, 채널톡 에디터에 그대로 옮겨 담을 수 있는 Markdown 설정안 문서(`output/campaign-plan/`)까지만 만듭니다.

| 케이스 | 요청 예시 |
|---|---|
| 재방문 유도 캠페인 | "최근 30일 방문 3회 이상인데 구매하지 않은 고객 대상으로 재방문 캠페인 만들어줘" |

채널톡 캠페인에는 FAQ 엑셀 같은 공식 대량 임포트 포맷이 없어, 이 스킬은 문서 생성까지만 하고 실제 캠페인 생성/발송은 사람이 채널톡 에디터에서 직접 진행합니다.

### 워크플로우 설계안 생성 (`channel-workflow`)

자연어 시나리오 요청 한 문장으로 채널톡 워크플로우(상담 자동화: 트리거·필터링·단계별 액션·분기) 설정안을 만듭니다. `channel-campaign`이 아웃바운드 마케팅 캠페인 전용인 것과 달리, 이 스킬은 인바운드 상담봇/자동화 시나리오 전용입니다. 실제 워크플로우를 생성하지 않으며, Markdown 설정안 문서(`output/workflow-plan/`)까지만 만듭니다.

| 케이스 | 요청 예시 |
|---|---|
| 기본 시나리오 요청 | "병원 진료 예약과 상담 관리하기" |
| 참고할 홈페이지 URL을 함께 제공 | "OO 동물병원 상담 자동화 만들어줘, https://oo-vet.com 참고해서" |

전화(IVR) 트리거·모듈형 워크플로우는 범위 밖입니다.

### 채널톡 설치 자동화 & Open API 개발 지원 (`channel-develop`)

채널톡이 공식 제공하는 설치 MCP 서버(`channel-talk-integration`)로 위젯 설치·이벤트 연동·회원 정보 연동을 대신 처리하거나(A), 채널톡 Open API(`https://api.channel.io`, 문서: [api-doc.channel.works](https://api-doc.channel.works))를 사용하는 연동 코드를 작성해줍니다(B). FAQ 엑셀 생성과 달리 프로젝트 코드를 직접 수정합니다.

| 케이스 | 요청 예시 |
|---|---|
| A. 위젯 설치 | "채널톡 설치해줘" |
| A. 이벤트 연동 | "이벤트 연동해줘" |
| A. 회원 정보 연동 | "회원 정보 연동해줘" |
| B. Open API 연동 코드 작성 | "유저챗 목록 가져오는 코드 짜줘" |
| B. Open API 연동 코드 작성 | "웹훅 등록하는 스크립트 만들어줘" |

MCP 서버는 리포지토리의 `src/.mcp.json`(플러그인 루트 기준 `.mcp.json`)에 번들되어 있어 플러그인을 설치/활성화하면 자동으로 기동되며, 최초 1회 MCP 서버 연결 승인이 필요합니다. B 작업은 해당 OpenAPI 스펙을 참고해 인증(`x-access-key`/`x-access-secret`)·버전 헤더(`Channel-Version`)·rate limit을 반영한 코드로 작성됩니다.

## 더 알아보기

내부 동작 방식(크롤링/서브에이전트 병렬 처리/질문 생성 규칙), 마켓플레이스 배포 절차, 알려진 한계는 [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md)에 정리되어 있습니다.
