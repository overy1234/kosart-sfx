# Kosart SFX

게임에 넣을 **효과음을 만들고 동작별 WAV로 내보내는 Codex 스킬**입니다. 텍스트로 원하는 소리를 설명하거나 직접 녹음한 소리를 재료로 쓸 수 있습니다. 언리얼 엔진에서는 같은 동작의 여러 소리를 하나의 Sound Cue로 묶어 재생할 수 있습니다.

Design original game sound effects, export reusable WAV variations and build Unreal Engine Sound Cues. Runs offline with Python and NumPy.

> $kosart-sfx 중갑 기사가 휘두르는 대검 소리를 만들어 줘. 허공을 가르는 소리는 묵직하게, 패링은 짧고 날카롭게. 갑옷에 맞는 소리와 돌바닥 발소리도 각각 5개씩 만들어서 언리얼에서 쓸 수 있게 해 줘.

## 어떤 소리를 만들 수 있나요?

| 구분 | 기본 동작 | 사용 예 |
| --- | --- | --- |
| 검 | `SwordSwing` · `Greatsword` · `Draw` · `Sheathe` | 일반 베기, 대검 강공격, 발도, 납도 |
| 전투 판정 | `ArmorHit` · `Hurt` · `Parry` | 중갑 명중, 플레이어 피격, 패링 성공 |
| 움직임 | `StoneStep` · `ArmoredStep` · `Dodge` · `Land` | 돌바닥과 중갑 발소리, 구르기, 착지 |
| 마법 | `Shockwave` · `FireBurst` | 지면 충격파, 화염 폭발 |
| UI와 환경 | `UISelect` · `WindLoop` | 메뉴 선택, 반복 재생할 바람 |

15개 기본 동작과 16가지 합성 재료를 제공합니다. 레이어별 재생 속도, 크기, 시작 시점을 바꾸거나 직접 만든 WAV를 섞어 새로운 동작을 설계할 수 있습니다. 영상이나 API 키 없이도 기본 효과음을 만들 수 있습니다.

## 시작하기

Python 3.10 이상을 준비합니다. 저장소를 내려받고 의존성을 설치한 후, 먼저 5가지 동작을 4가지 버전으로 만들어 보세요.

```sh
git clone https://github.com/overy1234/kosart-sfx.git
cd kosart-sfx
python -m pip install -r requirements.txt
python skills/kosart-sfx/scripts/bank.py work/iron --pack Iron --only SwordSwing Greatsword ArmorHit Parry StoneStep --variants 4
```

`work/iron/Listen.html`을 열면 소리 20개를 비교할 수 있습니다. 동작을 고르고 번호를 누르거나 **다른 소리**를 눌러 같은 동작의 변형을 들어 보세요. 주황색 세로선은 소리를 맞출 동작의 기준점입니다.

| 생성 파일 | 용도 |
| --- | --- |
| `WAV/` | 게임에 가져갈 48 kHz, 16비트 PCM 효과음. 위치를 갖는 소리는 기본 모노로 생성합니다. |
| `Listen.html` | 이름 검색, 파형, 재생 기준점, 버전별 비교와 WAV 저장 |
| `bank.json` | 동작, 큐 이름, 파일별 길이, 채널 수, 기준 샘플 위치, 피크, 체크섬 |
| `Import_Kosart.py` | UE 에디터에서 실행하는 선택형 Sound Wave 및 Sound Cue 생성 스크립트 |
| `Unreal.md` | 가져오기와 게임 이벤트 연결 안내 |

기본 세트를 전부 만들려면 `python skills/kosart-sfx/scripts/bank.py work/default`를 실행하세요. 일반 동작 14종은 각 4개, 바람 루프는 1개로 총 57개입니다. 다른 버전을 더 만들 때는 출력 폴더를 새로 지정합니다.

## 언리얼 엔진에 넣기

1. WAV만 필요하면 콘텐츠 브라우저에서 원하는 파일을 가져옵니다.
2. Sound Cue도 만들려면 **Python Editor Script Plugin**과 **Editor Scripting Utilities**를 켜고 에디터에서 출력 폴더의 `Import_Kosart.py`를 실행합니다. 같은 이름의 대상이 있는 경우 작업 전체를 건너뜁니다.
3. 위 예제에서는 `/Game/Audio/Kosart/Iron/Waves`와 `/Game/Audio/Kosart/Iron/Cues`에 에셋이 생깁니다. 여러 버전이 있는 큐는 Random 노드로 한 묶음을 모두 재생한 다음 다시 선택합니다.
4. 휘두르는 소리는 공격 애니메이션에, 갑옷 명중음은 충돌 판정에, 패링음은 패링 성공 분기에 연결합니다. 이렇게 하면 빗나간 공격에서도 칼바람만 납니다.

스크립트는 사운드 에셋만 만듭니다. 게임 로직과 애니메이션 연결은 프로젝트에 맞게 구성하세요. 자세한 설명은 [UE 5.9 적용 가이드](skills/kosart-sfx/references/unreal.md)에 있습니다.

## 내 효과음 설계하기

[대장간 예제](skills/kosart-sfx/examples/forge.json)는 몸통의 둔탁한 충격, 금속성 울림과 짧은 파편 소리를 각기 다른 시점에 겹칩니다.

```sh
python skills/kosart-sfx/scripts/bank.py --list
python skills/kosart-sfx/scripts/bank.py work/forge --pack Forge --recipe skills/kosart-sfx/examples/forge.json --seed 71
```

같은 설정과 시드를 사용하면 같은 환경에서 소리를 재현할 수 있습니다. 직접 녹음한 원본을 사용할 때는 FFmpeg를 추가로 설치하세요. 파일 자르기와 타격 시점 조절은 [효과음 설계 가이드](skills/kosart-sfx/references/bank.md)를 참고하세요.

## Codex 스킬 설치

[skills/kosart-sfx](skills/kosart-sfx) 폴더를 통째로 사용자 스킬 폴더에 복사하세요. Windows PowerShell에서는 저장소 루트에서 아래 명령을 실행합니다.

```powershell
$skills = Join-Path $HOME ".codex\skills"
$target = Join-Path $skills "kosart-sfx"
New-Item -ItemType Directory -Path $skills -Force | Out-Null
if (Test-Path -LiteralPath $target) { throw "kosart-sfx 폴더가 이미 있습니다." }
Copy-Item -LiteralPath ".\skills\kosart-sfx" -Destination $target -Recurse
```

Codex를 다시 시작한 뒤 `$kosart-sfx`와 함께 장면, 재질, 무게감, 길이, 필요한 버전 수를 알려 주세요. [스킬 지침](skills/kosart-sfx/SKILL.md)도 확인할 수 있습니다.

## 활용 예시 · 플레이 영상에서 소리 확인하기

만든 효과음을 게임 녹화에 배치해 타이밍과 음량을 미리 검토할 수 있습니다. 이 단계에는 FFmpeg와 ffprobe가 필요합니다. 아래 명령은 5.3초 결투를 소리로만 시뮬레이션합니다.

```sh
python skills/kosart-sfx/scripts/kosart.py render skills/kosart-sfx/examples/duel.json work/take-a
python skills/kosart-sfx/scripts/review.py work/take-a work/review.html
```

실제 녹화에는 `probe`로 오디오 트랙을 확인하고 [CSV 예제](skills/kosart-sfx/examples/markers.csv)를 편집합니다. `--audio mix`는 선택한 원본 트랙을 더하고, `--audio replace`는 새 믹스만 사용합니다. MP4 호환 영상은 재인코딩 없이 복사합니다. 자세한 순서와 선택형 체력바 분석, 두 버전 비교 방법은 [영상 타임라인 안내](skills/kosart-sfx/references/timeline.md)를 참고하세요.

## 테스트

```sh
python -m unittest discover -s tests -v
```

합성 결과의 재현성, 음량, 변형 구분, 루프 연결, 시간 정렬과 영상 보존을 검사합니다. FFmpeg나 선택 패키지 PyAV가 없으면 해당 검사만 건너뜁니다. 언리얼 에셋 생성은 에디터에서 별도로 확인합니다. 저장소 예제에는 개인 녹화물이나 외부 음원 파일이 들어 있지 않습니다.
