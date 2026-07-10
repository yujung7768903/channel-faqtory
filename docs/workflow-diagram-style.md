# 채널톡 워크플로우 다이어그램 스타일 가이드

`channel-campaign`, `channel-workflow` 두 스킬이 공유하는 Mermaid 다이어그램 작성 규칙. 채널톡 워크플로우 에디터의 실제 화면 구조(트리거 카드 → 단계 카드들이 화살표로 연결되고, 조건별로 아래로 갈라졌다가 다시 합쳐지는 구조)를 반영한다.

## 공통 규칙 (두 스킬 모두 적용)

- **방향은 항상 `flowchart TD`**(위→아래). 위쪽이 트리거, 아래로 갈수록 나중에 실행되는 액션. `LR`(좌우) 금지.
- **트리거 노드** 1개를 최상단에 두고 `classDef trigger`로 구분.
- **단계 노드**는 `A`, `B`, `C`... 알파벳 ID를 쓴다. 확인 필요/제약이 있는 단계는 라벨에 `⚠️`를 붙이고 `classDef warn`으로, 그 외는 `classDef step`으로 구분.
- **분기 엣지**는 반드시 화살표 라벨로 조건/버튼명을 표시(`-->|버튼명|`). 브랜치의 기본(default) 경로는 `|일치하지 않음|`으로 표시.
- **합류(convergence)**: 서로 다른 분기가 같은 다음 단계로 다시 모이면, 각 분기 노드에서 동일한 목적지 노드로 화살표를 그어 자연스럽게 표현(예: `A --> E`, `C --> E`).
- **루프**: 이전 단계로 되돌아가는 흐름이 필요하면 역방향 화살표(`E -->|다시 확인| A`)를 그대로 추가 — 순환을 억지로 선형으로 펼치지 않는다.

## classDef 기본값

```
classDef trigger fill:#2b2f38,stroke:#5b8def,color:#fff
classDef step fill:#1f2229,stroke:#3a3f4b,color:#fff
classDef warn fill:#1f2229,stroke:#e0a030,color:#fff
```

## 노드 라벨 규칙은 스킬마다 다르다

- **`channel-campaign`**: 2줄 라벨 — 1행 단계명, 2행 포함 액션 요약(예: `메시지 보내기 · 응답 버튼`). 다이어그램은 발송 채널이 "채널톡 메시지"이고 분기가 필요할 때만 선택적으로 포함.
- **`channel-workflow`**: 3줄 라벨(1행 단계명 / 2행 설명 / 3행 액션 종류) + 분기 엣지를 아이콘+짧은 텍스트로 압축(예: `-->|🏥 진료 예약|`). 다이어그램이 항상 필수. 자세한 규칙은 `src/skills/channel-workflow/SKILL.md` 참조.

## 참고 템플릿 (그대로 베끼지 말고 노드/엣지 개수와 라벨을 요청에 맞게 바꿔서 사용)

**예시 1 — 응답 버튼으로 여러 갈래로 나뉘었다가 일부가 합류하는 경우**

```mermaid
flowchart TD
    classDef trigger fill:#2b2f38,stroke:#5b8def,color:#fff
    classDef step fill:#1f2229,stroke:#3a3f4b,color:#fff
    classDef warn fill:#1f2229,stroke:#e0a030,color:#fff

    T["🔔 트리거\n새 상담을 시작할 때 챗봇"]:::trigger
    S0["단계 0: 인사\n메시지 보내기 · 응답 버튼"]:::step
    A["A. 예시 분기 A ⚠️\n메시지 보내기 · 입력폼 보내기 +3"]:::warn
    B["B. 예시 분기 B\n메시지 보내기 · 응답 버튼"]:::step
    E["E. 상담원 연결\n메시지 보내기"]:::step

    T --> S0
    S0 -->|조건 A| A
    S0 -->|조건 B| B
    A --> E
    B --> E
```

**예시 2 — 브랜치(조건 자동 분기) + 이후 두 갈래**

```mermaid
flowchart TD
    classDef trigger fill:#2b2f38,stroke:#5b8def,color:#fff
    classDef step fill:#1f2229,stroke:#3a3f4b,color:#fff

    T["🔔 트리거\n고객이 메시지를 보냈을 때"]:::trigger
    A["A. 조건 확인 (브랜치)"]:::step
    C["C. 조건 일치할 때\n메시지 보내기 · 우선순위 설정 +3"]:::step
    B["B. 조건 불일치할 때\n메시지 보내기 · 우선순위 설정 +3"]:::step

    T --> A
    A -->|브랜치 1| C
    A -->|일치하지 않음| B
```
