# 워크플로우
- 관련 문서: https://docs.channel.io/help/ko/categories/%EC%9B%8C%ED%81%AC%ED%94%8C%EB%A1%9C%EC%9A%B0-fede2424

## Trigger(트리거)
워크플로우가 동작하기 위한 시작 단계,

- 관련 문서: https://docs.channel.io/help/en/articles/%ED%8A%B8%EB%A6%AC%EA%B1%B0-2184bbc0

| Start a new chat via chatbot | 새 상담을 시작할 때 챗봇 |
| When an inquiry comes in | 상담이 인입되었을 때 |
| When a chat is in queue | 상담이 대기열에 있을 때 |
| When an agent opens a chat | 팀 멤버가 상담을 열었을 때 |
| When a customer sends a message | 고객이 메시지를 보냈을 때 |
| When an agent sends a message | 팀 멤버가 메시지 |
| When a customer is waiting for a reply | 상담 중 고객이 답변 |
| When an agent is waiting for a reply | 상담 중 팀 멤버가 답변 |
| When the chat is closed | 상담이 종료되었을 때 |
| IVR when a customer makes a call | 고객이 전화를 걸었 |
| When a customer call comes in | 전화 상담이 인입되었을 때 |
| When a call is in queue | 전화가 대기열에 있을 때 |
| When an agent makes a call | 팀 멤버가 전화를 걸었을 때 |
| When a call ends | 전화가 종료되었을 때 |
| Workflow Modules | 모듈형 워크플로우 |

## 필터링
### 고객 정보
- 이름
- 이메일
- 휴대폰 번호
- 유선 번호
- 회원 아이디
- 최근 접속 시간
- 고객 태그
- 고객 불러오기 태그
- 고객 설명
- 이름(성 제외)
- 성
- 회원 여부
- 상담 여부
- 유입 페이지 (초기값)
- 최근 주문 시간
- 도시
- 지역
- 국가
- 시간대
- 언어
- 이메일 수신거부
- 문자 수신거부
- 총 세션 수
- 웹 디바이스
- 웹 운영체제 이름
- 웹 운영체제
- 웹 브라우저 이름
- 웹 브라우저
- 웹 최근 접속 시간
- 웹 세션 수
- 앱 디바이스
- 앱 OS 이름
- 앱 OS
- 앱 이름
- 앱 버전
- 앱 최근 접속 시간
- 앱 세션 수
- 푸시토큰 유무
- 최초 접속 시간
- 최근 수정 시간
- 채널 내부 아이디
- UTM Campaign (초기값)
- UTM Content (초기값)
- UTM Medium (초기값)
- UTM Source (초기값)
- UTM Term (초기값)
- UTM Source

### 상담 정보
- 발신자 이름
- 발신자 ID

### 세그먼트
- 신규(최초 접속 시간 기준 설정 가능)
- 최근 접속(최근 접속 시간 기준 설정 가능)
- 최근 주문(최근 주문 시간 기준 설정 가능)

## Action(액션)
단계를 구성하는 요소

- 관련 문서: https://docs.channel.io/help/en/articles/%EC%95%A1%EC%85%98-33ffa757

### 콘텐츠 액션
| 액션(영어) | 한글 | 옵션 |
|---|---|---|
| AI Chatbot(ALF) Response | 고객 ALF 응대 | 답변 가이드(선택). AI 가 어떤 식으로 답변해야하는지 |
| Send message | 메시지 보내기 | 보낼 메세지 내용 |
| Send form | 입력폼 보내기 | 질문 리스트 |
| Receive customer message | 1회 답변 받기 ||
| Connect workflow module | 모듈형 워크플로우 연결 | 연동할 서비스 종류 |

### 다음 단계로 이동
| 액션(영어) | 한글 | 옵션                                                              |
|---|---|-----------------------------------------------------------------|
| Set buttons | 응답 버튼 | 버튼명 - 버튼을 누른 경우 이동할 단계                                          |
| Branches | 브랜치 | 브랜치명 - 핕터링 조건(고객 정보, 상담 정보, 메세지 내용, 운영시간) - 조건이 만족할 경우 이동할 다음 단계 |

### 백그라운드 액션
| 액션(영어) | 한글 | 옵션                                                              |
|---|---|-----------------------------------------------------------------|
| Set priority | 우선순위 설정 | 우선순위(높음, 보통, 낮음) |
| Assign | 담당자 배정 | |
| Unassign | 담당자 비우기 | |
| Assign team | 팀 배정 | |
| Unassign team | 팀 비우기 | |
| Set follower | 팔로워 설정 | |
| Remove followers | 팔로워 비우기 | |
| Set user tag | 고객 태그 설정 | 분류할 태그(불만, 칭찬, 버그 ) |
| Delete user tag | 고객 태그 삭제 | |
| Add chat tag | 상담 태그 설정 | 분류할 태그(불만, 칭찬, 버그 ) |
| Delete chat tag | 상담 태그 삭제 | |
| Add chat description | 상담 설명 추가 | 상담 설명 | 
| Quick action | 빠른 액션 | 핕터링 조건(고객 정보, 상담 정보, 메세지 내용, 운영시간) - 조건이 만족할 경우 이동할 다음 단계 - 조건이 만족할 경우 진행할 백그라운드 액션 |
| Send a message to Team chat | 팀챗 메시지 보내기 | 보낼 메시지 내용 |
| Write internal note | 내부대화 작성 | 대화 내용 |
| Send a text message | 문자 메시지 보내기 | 보낼 메시지 내용|
| Open a chat | 상담 열기 | |
| Snooze chat | 상담 보류 | |
| Close chat | 상담 종료 | |
| Send Message via Another Service | 다른 서비스로 메시지 보내기 | |


