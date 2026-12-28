# AI Battery

Gemini와 Claude의 남은 사용량을 화면 구석에 원형 게이지로 띄워 두는 작은 Windows 위젯입니다.

**[⬇ 설치 파일 내려받기 (AI-Battery-Setup.zip)](https://github.com/addy-x/ai-battery/releases/latest/download/AI-Battery-Setup.zip)** · [버전 기록](#버전-기록)

![라이트 테마와 다크 테마의 상세 보기, 오른쪽 아래는 평소의 작은 위젯](docs/images/themes.png)

| | |
|---|---|
| **연결한 것만** | Gemini, Antigravity Claude·GPT, Claude 구독 중 로그인한 것만 저절로 표시 |
| **한눈에 보는 남은 양** | 5시간 몫은 원, 주간 몫은 옆의 세로 막대, 30%와 10% 이하는 다른 색 |
| **방해하지 않는 위젯** | 반투명하고 클릭이 통과함, 작업 표시줄 위에도 올려 두기 |
| **Space로 펼치기** | 초기화까지 남은 시간, 지금 속도로 언제 바닥날지 |
| **알림** | 30%·10% 이하로 내려갈 때와 다시 찼을 때 한 번씩 |
| **내 취향대로** | 라이트·다크·시스템 테마, 불투명도 0~100%, 안 쓰는 항목 숨기기 |
| **Gemini 모델 고르기** | Antigravity CLI(`agy`)에서 쓸 기본 모델과 에포트 저장 |

그림의 숫자는 모두 예시입니다.

## 목차

1. [시작하기](#시작하기)
2. [위젯 보는 법](#위젯-보는-법)
3. [상세 보기와 옮기기](#상세-보기와-옮기기)
4. [트레이 메뉴](#트레이-메뉴)
5. [자주 묻는 질문](#자주-묻는-질문)
6. [값을 읽는 방법과 개인 정보](#값을-읽는-방법과-개인-정보)
7. [버전 기록](#버전-기록)
8. [개발](#개발)
9. [라이선스](#라이선스)

## 시작하기

### 필요한 것

64비트 Windows에서 씁니다. 관리자 권한도 Python도 필요 없습니다. 둘 중 쓰는 것만 있으면 됩니다.

| 보고 싶은 값 | 필요한 것 |
|---|---|
| Claude (구독) | 이 PC에 설치하고 로그인한 [Claude Code](https://code.claude.com/docs) |
| Gemini, Antigravity Claude·GPT | 이 PC에 설치하고 로그인한 Antigravity CLI(`agy`) |

### 설치

1. [AI-Battery-Setup.zip](https://github.com/addy-x/ai-battery/releases/latest/download/AI-Battery-Setup.zip)을 내려받아 압축을 풉니다. (우클릭 → `압축 풀기`)
2. 안에 있는 `AI-Battery-Setup.exe`를 실행합니다. "Windows의 PC 보호" 창이 뜨면 `추가 정보` → `실행`을 누릅니다. 서명하지 않은 파일이라 나오는 안내입니다.
3. `확인`을 누르면 설치되고, 끝나면 바로 켤 수 있습니다. 다음부터는 시작 메뉴에서 `AI Battery`를 찾습니다.
4. Claude Code나 `agy`에 로그인되어 있으면 저절로 나타납니다. 아직이면 위젯이 연결 방법을 알려 주고, 로그인한 뒤 1~2분 안에 원이 생깁니다.

설치하면 Windows에 로그인할 때 저절로 켜집니다. 트레이 메뉴의 `Windows 시작 시 자동 실행`에서 끌 수 있지만 다시 설치하면 또 켜집니다.

**새 버전**도 같은 방법으로 덮어 설치합니다. 설정은 그대로 남습니다. [Peddy](https://github.com/addy-x/peddy) 0.13.0 이상을 함께 쓰면 새 버전을 알려 주고, 누르면 업데이트까지 합니다.

### 지우기

Windows 설정 → 앱 → 설치된 앱에서 AI Battery를 제거합니다. 자동 실행 등록도 함께 지워집니다. 설정과 기록까지 지우려면 `~/.claude`에서 이름이 `ai-battery`로 시작하는 파일과 `claude-usage.json`을 지웁니다.

## 위젯 보는 법

![원은 5시간 몫, 세로 막대는 주간 몫. 아래는 넉넉할 때, 30% 이하, 10% 이하, 20분 넘게 못 읽었을 때](docs/images/gauge.png)

- **색:** 파랑은 Gemini, 보라는 Antigravity Claude·GPT, 주황은 Claude 구독입니다. 30% 이하면 노란색, 10% 이하면 빨간색으로 바뀝니다.
- **초기화:** 초기화 시각이 지나면 가득 찬 것으로 보여 줍니다.
- **나오는 원:** 연결된 서비스만 나옵니다. 하나면 하나, 셋이면 셋입니다. 로그아웃하면 사라지고, 값이 오래됐거나 인터넷이 끊긴 정도로는 사라지지 않습니다.
- **느낌표(!):** 로그인이 만료되어 다시 로그인해야 합니다. 상세 보기에 방법이 나옵니다.
- **흐린 원:** Claude 값을 20분 넘게 못 읽었다는 뜻입니다. Gemini와 Antigravity는 쓸 때만 읽고 그 사이에는 남은 양도 그대로라 흐려지지 않습니다.
- **보라색 원:** `agy`가 그 값을 알려 줄 때만 나옵니다. `agy` 안에서 쓰는 Opus·Sonnet의 몫이며 Claude 구독과는 따로 셉니다.

### 불투명도

![불투명도 100%, 70%, 40%일 때의 위젯](docs/images/opacity.png)

트레이 메뉴 `불투명도 조절…`에서 0~100%로 정합니다. 기본은 70%이고, 그보다 낮추면 밝은 배경에서 숫자가 잘 안 읽힐 수 있습니다. 0%면 위젯이 보이지 않고 Space에도 반응하지 않으니 트레이 메뉴에서 다시 올립니다. 상세 보기는 항상 거의 불투명합니다.

## 상세 보기와 옮기기

평소에는 보여 주기만 하고 마우스 클릭은 뒤에 있는 창으로 갑니다. 조작은 마우스를 위젯 위에 두고 Space로 합니다.

| 하고 싶은 것 | 방법 |
|---|---|
| 상세 보기 열기·닫기 | Space를 톡 누르기. 마우스가 벗어나도 닫힙니다 |
| 위젯 옮기기 | Space를 누른 채 마우스를 움직이고, 놓을 자리에서 떼기 |

위젯 위에서 누른 Space는 뒤의 앱에 입력되지 않습니다. 위치는 기억하고 화면 밖으로는 나가지 않습니다.

- **소진 예상:** 최근 속도로 계산해 초기화 전에 바닥날 것 같을 때만 "이 속도면 …"이 나옵니다. 기록이 5시간 몫은 10분, 주간 몫은 3시간 넘게 쌓여야 합니다.
- **모델과 에포트:** 고른 값은 `~/.claude/jam.json`에 저장됩니다. 아직 공개하지 않은 Claude Code용 Gemini 스킬이 이 값을 읽습니다. 그 스킬이 없으면 골라도 달라지는 것이 없습니다.
- **대신 읽은 양(추정):** 같은 스킬이 Gemini에게 읽힌 토큰 수입니다. 기록이 없으면 나오지 않습니다.
- **Claude 구독의 모델:** 여기서 고를 수 없습니다. Claude Code 안에서 바꿉니다.

## 트레이 메뉴

작업 표시줄 오른쪽의 파란 원을 우클릭합니다. 가운데는 `표시할 항목`, 오른쪽은 `테마`를 연 모습입니다.

![트레이 메뉴와 표시할 항목, 테마 메뉴](docs/images/menu.png)

- **표시할 항목:** 연결했지만 안 보고 싶은 원을 숨깁니다. 숨긴 항목은 다시 연결해도 숨겨져 있고 알리지 않습니다. 보이는 원이 하나뿐이면 그것은 끌 수 없습니다. 연결하지 않은 항목에는 "(연결 안 됨)"이 붙습니다.
- **테마:** 기본은 시스템 따르기입니다. Windows의 앱 모드를 바꾸면 3초 안에 따라갑니다.
- **알림:** `부족하거나 다시 차면 알림`에서 끕니다.

## 자주 묻는 질문

<details>
<summary><b>위젯이 안 보여요</b></summary>

<br>

1. 시작 메뉴에서 AI Battery를 한 번 더 실행합니다. 숨겨 둔 위젯이면 다시 나타납니다.
2. 트레이 메뉴 `불투명도 조절…`을 열어 0%에 가깝지 않은지 봅니다.
3. 독점 전체 화면 게임에서는 가려집니다.

트레이 아이콘도 없으면 작업 표시줄 오른쪽의 `^`를 눌러 봅니다. 오류는 `~/.claude/ai-battery.log`에 남습니다.

</details>

<details>
<summary><b>"연결된 서비스가 없어요"라고 나와요</b></summary>

<br>

이 PC에 로그인된 Claude Code나 Antigravity CLI(`agy`)가 없다는 뜻입니다. 터미널에서 `claude auth login`이나 `agy login`을 실행합니다. 쓰는 것 하나만 해도 됩니다. "켜 둔 항목이 없어요"가 나오면 트레이 메뉴 `표시할 항목`에서 켭니다.

</details>

<details>
<summary><b>Claude 사용량이 안 나와요</b></summary>

<br>

- Claude Code가 설치되어 있고 구독 계정으로 로그인되어 있는지 봅니다. 터미널에서 `claude auth login`을 실행하거나 트레이 메뉴 `Claude 다시 로그인…`을 누릅니다.
- 로그인한 뒤 트레이 메뉴 `Claude 지금 갱신`을 누릅니다.
- 그래도 안 되면 Anthropic이 사용량 주소를 바꿨을 수 있습니다. [비공식 주소](#값을-읽는-방법과-개인-정보)를 쓰고 있어서 생길 수 있는 일입니다.

</details>

<details>
<summary><b>Gemini 사용량이 안 나와요</b></summary>

<br>

트레이 메뉴 `Gemini 지금 갱신`을 누릅니다. 상세 보기 아래쪽에 "agy를 찾지 못했어요"가 나오면 Antigravity CLI가 없는 것입니다. 원에 느낌표가 있으면 터미널에서 `agy login`을 실행합니다. Gemini 값은 처음 연결됐을 때만 저절로 읽으므로 최신 값이 필요할 때마다 눌러 줍니다.

</details>

<details>
<summary><b>"Claude 로그인이 필요해요" 창이 떠요</b></summary>

<br>

Claude Code의 로그인 기간이 끝났습니다. `로그인`을 누르면 창이 열리고, 브라우저에서 로그인을 마치면 바로 다시 읽습니다. `나중에`를 누르면 1시간 뒤에 다시 묻습니다.

</details>

<details>
<summary><b>토큰을 쓰나요?</b></summary>

<br>

사용량을 읽는 데는 쓰지 않습니다. Claude 로그인이 만료됐을 때만 갱신하려고 `claude`를 한 번 짧게 실행합니다(Haiku, 약 700토큰). 쉬는 중이었다면 이 호출로 5시간 창이 시작될 수 있습니다.

</details>

<details>
<summary><b>Peddy와는 무슨 관계인가요?</b></summary>

<br>

[Peddy](https://github.com/addy-x/peddy)는 작업 표시줄을 돌아다니는 펫입니다. AI Battery가 저장한 값과 연결 상태를 읽어 같은 항목을 말풍선으로도 보여 줍니다(Peddy 0.7.0부터). 서로 없어도 따로 쓸 수 있습니다.

</details>

<details>
<summary><b>설치 파일이 실행되지 않아요</b></summary>

<br>

"Windows의 PC 보호" 창에서는 `추가 정보` → `실행`을 누릅니다. 스마트 앱 컨트롤이 켜진 PC에서는 서명하지 않은 파일이 막힐 수 있습니다.

</details>

## 값을 읽는 방법과 개인 정보

**Claude.** 5분마다 Claude Code의 `/usage`가 읽는 주소(`api.anthropic.com/api/oauth/usage`)에 묻습니다. **비공식 주소라 Anthropic이 바꾸면 깨질 수 있습니다.** `~/.claude/.credentials.json`에 있는 Claude Code 로그인을 `api.anthropic.com`에 보내는 요청에만 쓰고, 화면이나 다른 파일에 남기지 않습니다. 로그인 파일을 직접 고치지도 않습니다.

**Gemini와 Antigravity.** `Gemini 지금 갱신`을 누르면 `agy usage`를 창 없이 실행합니다. 고를 수 있는 모델은 켤 때와 하루에 한 번 `agy models`로 읽습니다. 둘 다 무료입니다.

**연결 상태.** Claude는 Claude Code의 로그인 파일로, Gemini와 Antigravity는 `agy`의 대답으로 압니다. `agy`가 설치되거나 로그인·로그아웃했는지는 1분마다 Windows 자격 증명 목록에서 이름만 확인하고, 달라졌을 때 `agy models`를 다시 부릅니다. 로그인 내용은 읽지 않습니다. 만료인지 인터넷이 끊긴 것인지 가릴 때는 로그인 정보 없이 `api.anthropic.com`이나 `oauth2.googleapis.com`이 대답하는지만 봅니다.

<details>
<summary><b>로그인이 만료되면 하는 일</b></summary>

<br>

- `claude`를 창 없이 한 번 짧게 실행해 Claude Code가 스스로 로그인을 갱신하게 하고 다시 읽습니다.
- 모델은 별칭 `haiku`로 부릅니다. 그런 모델이 없다고 하면 모델 목록(`api.anthropic.com/v1/models`)에서 가장 새 Haiku 안정판을 골라 다시 해 봅니다.
- 그래도 안 되면 Windows 알림으로 한 번 알리고 1시간마다 다시 시도합니다.
- 로그인 기간이 아예 끝났으면 갱신해도 소용이 없어서 `claude`를 실행하지 않고 로그인 창을 띄웁니다.

</details>

<details>
<summary><b>저장하는 파일</b></summary>

<br>

모두 이 PC의 `~/.claude`에 있습니다.

| 파일 | 내용 |
|---|---|
| `ai-battery.json` | 위치, 테마, 불투명도, 숨긴 항목 같은 설정 |
| `ai-battery-status.json` | 서비스마다 연결 상태(`on`, `login`은 다시 로그인 필요, `off`). Peddy도 읽습니다 |
| `ai-battery-history.json` | 소진 예상에 쓰는 지난 값 |
| `ai-battery-models.json`, `ai-battery-agy-models.json` | 찾아 둔 모델 이름 |
| `ai-battery.log` | 시작·종료와 오류 |
| `claude-usage.json` | 마지막으로 읽은 Claude 사용량 |
| `jam-usage.json` | 마지막으로 읽은 Gemini·Antigravity 사용량 |
| `jam.json`, `jam-saved.json` | 고른 모델과 에포트, 대신 읽은 양. Gemini 스킬과 함께 씁니다 |

</details>

## 버전 기록

최신 버전이 위에 있습니다. 바뀐 점 전체는 [변경 기록](CHANGELOG.md)에, 설치 파일은 [Releases](https://github.com/addy-x/ai-battery/releases)에 있습니다. Releases에는 첫 공개 버전인 1.0.5부터 있습니다.

| 버전 | 나온 날 | 바뀐 점 |
|---|---|---|
| 1.1.0 | 2026-12-24 | 연결된 서비스만 표시, 로그인이 만료되면 느낌표로 안내, Peddy와 같은 항목 표시 |
| 1.0.5 | 2026-12-23 | 화면 배율이 100%보다 클 때 글자가 겹치던 문제를 고침, MIT 라이선스, 첫 공개 릴리스 |
| 1.0.4 | 공개 전 | 더블클릭으로 설치하는 설치 파일 |
| 1.0.3 | 공개 전 | 로그인할 때 자동 실행, 불투명도 0~100% |
| 1.0.2 | 공개 전 | Claude 로그인 기간이 끝나면 창으로 알리고 바로 로그인 |
| 1.0.1 | 공개 전 | 오류가 나도 멈추지 않음, 새 모델 저절로 표시, Claude 로그인 자동 갱신 |
| 1.0.0 | 공개 전 | 첫 설치판. 원형 게이지, 상세 보기, 알림, 테마 |

## 개발

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller pytest
.venv\Scripts\pythonw.exe -m ai_battery             # 설치하지 않고 소스로 실행
.venv\Scripts\python.exe -m pytest tests -q         # 테스트
.venv\Scripts\python.exe packaging\build.py         # dist에 앱, AI-Battery-Setup.exe와 zip
powershell -ExecutionPolicy Bypass -File packaging\install.ps1   # 빌드한 것을 이 PC에 설치
```

- 설치하면 켜져 있던 앱이 꺼지니 다시 켭니다. 프로그램은 `%LOCALAPPDATA%\Programs\AI Battery`에 들어갑니다.
- 빌드하는 동안에는 소스를 고치지 않습니다. 고치던 중간 코드가 exe에 들어갑니다.
- 테스트는 실제 `~/.claude` 파일과 사용량 주소에 손대지 않습니다.
- 연결됐는지는 `ai_battery/connection.py`에서만 정합니다.
- 색은 `ai_battery/theme.py`에 모여 있습니다.
- 새 버전을 낼 때는 `ai_battery/__init__.py`의 버전, CHANGELOG, 이 README의 버전 기록 표를 같은 버전으로 고칩니다.

이 README의 그림은 앱의 그리기 코드에 예시 값을 넣어 만든 것입니다.

## 라이선스

AI Battery는 [MIT License](LICENSE)입니다. (Copyright (c) 2026 Addy) 저작권 표시와 라이선스 글만 남기면 누구나 쓰고, 고치고, 나눠 줄 수 있습니다.

함께 쓰는 라이브러리는 각자의 라이선스를 따릅니다. 전체 목록은 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)에 있고, 전문은 설치 폴더의 `licenses`에 들어 있습니다.

| 라이브러리 | 쓰는 곳 | 라이선스 |
|---|---|---|
| [pystray](https://github.com/moses-palmer/pystray) | 트레이 아이콘과 메뉴 | LGPL-3.0 |
| [Pillow](https://github.com/python-pillow/Pillow) | 게이지 그림 | MIT-CMU |
| [six](https://github.com/benjaminp/six) | pystray가 씀 | MIT |
