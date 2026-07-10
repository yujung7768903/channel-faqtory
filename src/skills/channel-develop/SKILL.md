---
name: channel-develop
description: 채널톡이 공식 제공하는 설치 MCP 서버(channel-talk-integration)로 위젯 설치·이벤트·회원 정보 연동을 처리하고, 채널톡 Open API(api-doc.channel.works)를 참고해 유저챗·메시지·웹훅·봇 등을 다루는 API 연동 코드 작성까지 도와줍니다.
---

# channel-develop

채널톡 관련 개발 요청 두 가지를 처리합니다.

- **A. 초기 세팅** — 채널톡 공식 설치 MCP 서버로 "채널톡 설치해줘" 같은 자연어 요청만으로 SDK 설치·이벤트 연동·회원 정보 연동을 끝냅니다.
- **B. Open API 개발 지원** — "웹훅 등록하는 코드 짜줘", "유저챗 목록 가져오는 스크립트 만들어줘" 같은 요청에 대해 채널톡 Open API(`https://api.channel.io`) 문서를 참고해 연동 코드를 작성합니다.

FAQ 엑셀을 생성하는 `faqtory`/`faqtory-audio`와 달리, 이 스킬은 사용자 프로젝트의 코드를 실제로 수정하거나 API 연동 코드를 새로 작성합니다.

`channel-talk-integration` MCP 서버는 플러그인 루트의 `.mcp.json`에 번들되어 있어, 이 플러그인이 활성화되면 자동으로 기동됩니다 — 별도로 프로젝트에 설정을 추가할 필요가 없습니다. (단, 이 서버는 위젯 **설치** 전용이며 Open API 호출용 MCP가 아닙니다 — B 작업에는 쓰지 않습니다.)

## Instructions

**진행 상황 안내는 항상 한국어로.**

먼저 사용자 요청이 A(설치/연동 자동화)인지 B(Open API 연동 코드 작성)인지 판단하세요. 둘 다 걸치는 요청이면 순서대로 진행하세요.

### A. 초기 세팅 (위젯 설치 / 이벤트 연동 / 회원 연동)

1. **도구 사용 가능 여부 확인**

   현재 사용 가능한 도구 중 `channel-talk-integration` MCP 서버가 제공하는 도구(설치/이벤트 연동/회원 연동 관련)를 찾으세요.

   - 찾을 수 없으면 사용자에게 "이 플러그인의 MCP 서버 연결을 아직 승인하지 않았거나 재연결이 필요합니다. 에디터에서 플러그인 MCP 서버 연결을 승인한 뒤 다시 요청해주세요"라고 안내하고 중단하세요.
   - 최초 호출 시 브라우저 로그인(OAuth) 창이 뜰 수 있습니다 — 사용자에게 로그인 완료를 안내하고 대기하세요.

2. **설치 요청 실행**

   사용자의 요청(예: "채널톡 설치해줘", "이벤트 연동해줘", "회원 정보 연동해줘")을 해당 MCP 도구에 그대로 전달해 호출하세요. 도구가 프로젝트 정보(프레임워크 등)를 요구하면, 먼저 `package.json` 등으로 현재 프로젝트의 프레임워크(React/Next.js/Vue/순수 HTML 등)를 확인해 함께 전달하세요.

   - 도구 호출이 실패하면 에러 메시지를 그대로 사용자에게 보여주고 중단하세요 (임의로 재시도하거나 값을 추측해 채우지 마세요).

3. **요약 보고**

   변경된 파일 목록, 삽입된 코드 위치, 완료된 연동 항목(설치/이벤트/회원)을 사용자에게 보고하세요. 회원 정보 연동을 진행했다면, 예측 가능한 `memberId`(사용자 ID·이메일 등) 단독 사용 시 무단 접근 위험이 있으므로 `memberHash` 활성화를 권장한다고 안내하세요.

### B. Open API 개발 지원

사용자가 채널톡 Open API(유저챗, 메시지, 웹훅, 봇, 캠페인, 매니저, 그룹, 이벤트 등)를 호출하는 코드나 스크립트 작성을 요청하면:

1. **최신 스펙 확인**

   OpenAPI 3.1 스펙은 `https://api-doc.channel.works/docs/openapi.en.yaml` (한국어는 `openapi.ko.yaml`)에서 받을 수 있습니다. 8,000줄이 넘으므로 전체를 한 번에 읽지 말고, 필요한 태그/경로만 잘라서 확인하세요:

   ```bash
   curl -sL https://api-doc.channel.works/docs/openapi.en.yaml -o /tmp/channel-openapi.yaml
   # 예: UserChat 관련 경로만 확인
   awk '/^paths:/,0' /tmp/channel-openapi.yaml | grep -A 30 '/open/user-chats:'
   ```

   주요 태그: `Announcement`, `Bot`, `Campaign`, `Channel`, `ChatTag`, `Event`, `Group`, `Manager`, `Meet`, `OneTimeMsg`, `Plugin`, `Redirection`, `User`, `UserChat`, `Webhook`.

2. **핵심 규칙**

   - Base URL: `https://api.channel.io`
   - 인증: 모든 요청에 헤더 `x-access-key`, `x-access-secret` 필요 (채널톡 대시보드에서 발급). 자격증명은 절대 하드코딩하지 말고 환경 변수로 받으세요.
   - 버전: `Channel-Version: YYYY-MM-DD` 헤더로 날짜 기반 버전 고정(예: `2026-06-01`). 생략하면 서버가 기본 버전을 적용하고 `Warning` 헤더로 알려줍니다. 프로덕션 코드에는 명시적으로 버전을 고정하세요.
   - Rate limit: 채널 단위 leaky bucket. `GET /open/user-chats` 목록 조회는 버킷 100·10 req/s, 그 외 엔드포인트는 1,000·10 req/s(엔터프라이즈는 전체 1,000·50 req/s). 429 응답 시 `x-ratelimit-reset`을 참고해 재시도 로직을 넣으세요.
   - 페이지네이션은 `cursor`/`limit` 쿼리 파라미터(opaque cursor) 방식입니다.

3. **코드 생성**

   사용자 프로젝트의 언어/런타임에 맞춰 작성하세요(예: Node.js는 `fetch`/`axios`, Python은 `requests`). 요청/응답 바디는 스펙의 `components.schemas`를 확인해 필드명을 정확히 맞추세요. 에러 응답은 400/401/403/404/422/429 공통 스키마를 따릅니다.

4. **채널톡 공식 Open API MCP (선택)**

   AI 에이전트에서 직접 엔드포인트를 호출/탐색하고 싶다면 채널톡이 별도로 배포하는 공식 Open API MCP 서버(`@channel.io/open-api-mcp`, npm, stdio)를 안내할 수 있습니다. 이 플러그인에는 번들되어 있지 않으므로, 사용자가 원할 때만 등록 방법을 안내하세요(자격증명은 `CHANNEL_ACCESS_KEY`/`CHANNEL_ACCESS_SECRET` 환경 변수).

5. **요약 보고**

   생성/수정한 파일, 호출한 엔드포인트, 남은 설정(자격증명 발급, 웹훅 URL 등록 등)을 사용자에게 보고하세요.
