# Kosart SFX

게임 영상에서 검이 허공을 가르는 순간, 갑옷에 닿는 순간, 패링에 성공한 순간을 따로 표시해 효과음을 편집하는 **Codex 스킬과 로컬 도구**입니다.

Create, sync and review gameplay sound effects with an editable cue sheet, a local mixer and a Korean A/B player. The examples run offline with Python and FFmpeg.

| 하고 싶은 일 | 도구 |
| --- | --- |
| 녹화에 소리가 있는지 확인 | `kosart.py probe`가 모든 오디오 트랙을 끝까지 읽고 무음 여부를 표시합니다. |
| 공격과 피격 시점 찾기 | `spot.py`가 빨간 체력바의 변화를 찾습니다. 장면을 확인하고 CSV에 동작을 적습니다. |
| 빠르게 효과음 붙이기 | `cues.py`가 10가지 동작에 맞춰 효과음을 겹치고 속도와 음색에 차이를 줍니다. |
| 음색과 공간감 조절 | JSON에서 직접 녹음한 소리, 접촉 시점, 좌우 이동, 잔향, 트랙별 음량을 조절합니다. |
| 영상과 분리 음원 만들기 | `kosart.py render`가 MP4, 48 kHz 24비트 WAV, 효과음 배치표, 음량 보고서를 만듭니다. |
| 장면별로 두 버전 비교 | `review.py`가 파형, 검색, 반복 재생, A/B 선택 저장 기능이 있는 HTML을 만듭니다. |

## 1. 설치

Python 3.10 이상과 `ffmpeg`, `ffprobe`가 필요합니다. FFmpeg는 AAC 인코더, `astats` 및 `ebur128` 필터를 지원하는 빌드를 사용하세요. 기본 합성과 편집에는 API 키가 필요 없습니다.

```sh
git clone https://github.com/overy1234/kosart-sfx.git
cd kosart-sfx
python -m pip install -r requirements.txt
ffmpeg -version
ffprobe -version
```

체력바 분석도 사용하려면 `python -m pip install av`로 PyAV를 설치합니다.

### Codex에서 사용하기

저장소의 [skills/kosart-sfx](skills/kosart-sfx) 폴더를 통째로 사용자 스킬 폴더에 복사합니다. Windows PowerShell에서는 저장소 루트에서 다음을 실행합니다. 이미 설치되어 있으면 기존 폴더를 유지합니다.

```powershell
$skills = Join-Path $HOME ".codex\skills"
$target = Join-Path $skills "kosart-sfx"
New-Item -ItemType Directory -Path $skills -Force | Out-Null
if (Test-Path -LiteralPath $target) { throw "kosart-sfx 폴더가 이미 있습니다." }
Copy-Item -LiteralPath ".\skills\kosart-sfx" -Destination $target -Recurse
```

Codex를 다시 시작하고 영상 파일을 첨부한 뒤 이렇게 요청해 보세요.

> $kosart-sfx 이 게임 영상을 보고 발걸음과 구르기, 검을 휘두르는 소리, 명중음과 패링음을 맞춰 줘. 빗나간 공격에는 바람 소리만 넣고 원래 대화는 살려 줘. 편집 영상과 주요 장면을 다시 들을 수 있는 검토 화면을 만들어 줘.

## 2. 영상 없이 먼저 들어보기

이하 명령은 저장소 루트 기준입니다. [5.3초 결투 예제](skills/kosart-sfx/examples/duel.json)는 걷기, 헛스윙, 금속 충돌과 지면 충격을 합성합니다.

```sh
python skills/kosart-sfx/scripts/kosart.py render skills/kosart-sfx/examples/duel.json work/take-a
python skills/kosart-sfx/scripts/review.py work/take-a work/listen.html
```

`work/listen.html`을 브라우저에서 열고 오른쪽 목록에서 `block`이나 `ground`를 선택합니다. 재생 구간은 기준 시점 앞 0.55초부터 뒤 1.05초까지입니다. 다시 렌더링할 때는 새 폴더 이름을 사용합니다.

## 3. 내 게임 영상에 적용하기

`capture.mp4`를 자신의 영상 경로로 바꾸세요. 첫 번째 명령은 오디오 트랙을 검사합니다. 두 번째는 선택 사항입니다. 예시 좌표는 영상에 맞게 바꿔 주세요.

```sh
python skills/kosart-sfx/scripts/kosart.py probe capture.mp4
python skills/kosart-sfx/scripts/spot.py capture.mp4 candidates.csv --bar player:100,50,380,6 --bar boss:420,992,1080,6
```

`--bar`에는 `이름:x,y,너비,높이`를 원본 픽셀 기준으로 적습니다. 왼쪽부터 빨갛게 채워지는 수평 막대에 맞춰져 있습니다. UI가 숨거나 전투가 다시 시작될 때도 변화가 기록되므로 화면을 확인한 뒤 `action`을 채우세요. 빈칸이나 `skip`은 건너뜁니다.

### 동작을 시간표로 만들기

`candidates.csv`를 복사해 `confirmed.csv`로 편집하거나 [CSV 예제](skills/kosart-sfx/examples/markers.csv)처럼 직접 만드세요. `at`은 초 단위입니다. 검이 휘둘러진 뒤 맞았다면 두 줄에 나눠 적습니다.

```csv
at,action,id,pan,db
0.350,step,step-001,-0.1,-1
1.120,swing,swing-001,0.2,0
1.210,hit,hit-001,0.2,0
2.180,heavy,heavy-001,-0.1,-2
2.290,parry,parry-001,0.0,-1
```

`step`, `land`, `roll`, `swing`, `heavy`, `hit`, `hurt`, `parry`, `shock`, `signal`을 지원합니다. `pan`은 왼쪽 −1부터 오른쪽 1까지, `db`는 기본 효과음 대비 음량 조절값입니다.

```sh
python skills/kosart-sfx/scripts/cues.py confirmed.csv edit.json
python skills/kosart-sfx/scripts/kosart.py render edit.json work/cut-a --video capture.mp4 --audio mix --track 0 --source-db -3
python skills/kosart-sfx/scripts/review.py work/cut-a work/review.html
```

- **원래 소리를 유지할 때**는 `--audio mix --track 0`처럼 확인한 트랙 번호를 적습니다. 번호는 0부터 시작합니다. 여러 트랙을 살리려면 미리 동기화해 하나로 합치세요.
- **무음 영상이거나 원래 소리를 모두 교체할 때**는 `--audio mix --track 0 --source-db -3` 부분을 `--audio replace`로 바꿉니다.
- **직접 만든 효과음을 쓸 때**는 `edit.json`의 해당 음원을 `{"file":"audio/strike.wav","anchor":0.08}`처럼 바꾸세요. 속도를 바꿔도 파일의 0.08초 지점이 지정한 시점에 오도록 정렬됩니다.

### 결과 확인

`work/cut-a/game.mp4`에는 첫 번째 영상 스트림을 재인코딩 없이 복사하고 새 스테레오 AAC 트랙 하나를 넣습니다. 기존 파일은 따로 보존하세요. 출력에는 다른 오디오, 자막, 챕터가 포함되지 않습니다.

`master.wav`는 전체 음원입니다. `stems/`의 분리 트랙은 잔향까지 한 번씩 합치면 마스터를 재구성할 수 있습니다. `events.json`에는 실제 샘플 위치와 잘린 구간이, `report.json`에는 음량과 인코딩 후 피크가 기록됩니다.

같은 길이의 수정본 `work/cut-b`를 만든 뒤 아래 명령을 실행합니다. HTML은 미디어를 상대 경로로 참조하므로 폴더 구조를 유지하세요. 평가 내역은 페이지를 닫기 전에 저장합니다.

```sh
python skills/kosart-sfx/scripts/review.py work/cut-a work/compare.html --other work/cut-b --label-a A --label-b B
```

## 범위와 검증

- 동작 판단은 영상 검토가 필요합니다. 체력바 분석만으로 헛스윙이나 패링 성공을 판정할 수 없습니다.
- 편집기는 짧은 게임 영상을 기준으로 설계했습니다. 메모리 사용량은 영상 길이와 트랙 수에 따라 늘어납니다. 긴 영상은 장면별로 나누고 잔향을 위한 여유를 두세요.
- 입력 영상 코덱이 MP4에 담길 수 있어야 합니다. 브라우저에서 재생이 안 되면 로컬 플레이어로 확인하세요. 오디오 전용 결과는 WAV로 검토할 수 있습니다.
- [스킬 사용 지침](skills/kosart-sfx/SKILL.md)과 [타임라인 규격](skills/kosart-sfx/references/timeline.md)에 세부 옵션을 정리했습니다.
- `python -m unittest discover -s tests -v`로 재현성, 타이밍, 체력바 변화, 원본 트랙 선택, 영상 보존, 분리 음원 재합성을 검사합니다. 외부 영상이나 음원이 필요 없습니다. FFmpeg와 선택 패키지 PyAV가 없으면 관련 검사는 건너뜁니다.

## 참고한 작업 방식

[yorusd1의 Yoru Game SFX](https://github.com/yorusd1/yoruskills/tree/8ca7a9bc9acf2ba01d8e134403b7aa3eb68a0e2b/skills/yoru-game-sfx)에서 동작을 관찰하고 여러 소리를 비교한 뒤 장면에 맞춰 검토하는 방식을 참고했습니다. Kosart SFX의 스킬 문서, 파이썬 코드, 합성 예제와 검토 화면은 새로 작성했습니다. 원본 스킬 파일과 사용자 녹화물은 포함하지 않았습니다.

원본 저장소의 [라이선스 안내](https://github.com/yorusd1/yoruskills/blob/8ca7a9bc9acf2ba01d8e134403b7aa3eb68a0e2b/LICENSE.md)와 [출처 안내](https://github.com/yorusd1/yoruskills/blob/8ca7a9bc9acf2ba01d8e134403b7aa3eb68a0e2b/SOURCES.md)를 참고하세요. 실제 프로젝트에 추가하는 영상과 효과음은 사용 권한을 확인하세요.
