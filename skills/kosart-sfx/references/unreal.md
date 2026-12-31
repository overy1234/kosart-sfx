# Kosart SFX를 언리얼에서 사용하기

`Listen.html`을 열고 동작을 선택해 음색을 비교하세요. 각 WAV는 독립적인 효과음입니다. 검이 지나가는 소리와 실제 명중음은 서로 다른 이벤트입니다. 이 폴더를 옮길 때는 `WAV/`와 `bank.json`도 함께 보관하세요.

## UE 5.9로 가져오기

**수동**으로 가져오려면 콘텐츠 브라우저에서 원하는 폴더를 열고 `WAV/` 안의 파일을 선택해 Import 합니다. 한 동작에 해당하는 Sound Wave들을 선택한 다음 우클릭 메뉴에서 하나의 Sound Cue로 묶을 수 있습니다.

**자동**으로 가져오려면 별도 폴더에 압축을 풀고 Python Editor Script Plugin과 Editor Scripting Utilities가 활성화된 UE 5.9 프로젝트를 엽니다. 에디터의 Python 스크립트 실행 메뉴에서 이 폴더의 `Import_Kosart.py`를 선택하세요. 외부 터미널의 일반 Python에서는 실행할 수 없습니다. 신뢰할 수 있는 스크립트만 실행하세요.

- 스크립트는 WAV의 체크섬, 길이, 포맷을 검사합니다. `/Game/Audio/Kosart/팩이름/Waves`에 Sound Wave들을, 같은 팩의 `Cues`에 동작별 Sound Cue를 만듭니다. 맵과 캐릭터 코드는 수정하지 않습니다.
- 같은 이름의 대상이 하나라도 있으면 전체 가져오기를 건너뜁니다. 다른 버전은 `--pack`에 새 이름을 주고 생성하세요. 실행 중 오류가 발생하면 이미 저장된 일부 에셋이 남을 수 있으니 Output Log를 확인하세요.
- 여러 WAV가 연결된 큐는 Random 노드에서 `Randomize Without Replacement`를 사용합니다. 한 묶음의 선택지를 한 차례씩 재생한 뒤 새로 뽑습니다. 한 파일짜리 큐는 Wave Player를 직접 연결합니다.
- 불러오기 후에는 콘텐츠 브라우저에서 `SC_`로 시작하는 큐를 미리 들어 보세요. `bank.json`의 `cue`는 해당 이름이고 `files`는 그 안에 들어간 효과음입니다. 자동 스크립트는 입력이나 전투 이벤트에 큐를 직접 연결하지 않습니다.

## 게임에서 재생할 시점

| 소리 | 연결 위치 |
| --- | --- |
| 검 휘두르기, 발도, 납도 | 애니메이션의 Play Sound 노티파이에 동작별 큐를 넣습니다. `Listen.html`에 표시된 시간만큼 동작보다 앞에 배치하세요. 예를 들어 검이 가장 빠른 때가 0.50초이고 기준점이 145 ms라면 0.355초에 노티파이를 둡니다. |
| 발걸음, 구르기 | 발이 닿는 프레임을 기준으로 맞춥니다. 좌우 발 소켓에 연결할 때는 중복된 기존 노티파이가 없는지 확인하세요. |
| 명중, 피격 | 충돌 또는 피해가 확정될 때만 재생합니다. 한 번의 공격이 여러 프레임에 걸쳐 닿더라도 동일 대상에는 의도한 횟수만 재생하세요. |
| 패링 | 방어 판정 성공 분기에서 재생하고 같은 판정에서 일반 명중음을 중복 호출하지 않습니다. |
| 충격파, 화염 | 스킬이 발동한 월드 위치에서 재생합니다. 적의 체력이 감소하는지와 분리합니다. |
| UI, 환경음 | UI는 2D 재생에, 반복 환경음은 별도 Audio Component에 연결합니다. 루프는 장면을 떠날 때 페이드아웃합니다. |

월드 위치에서 들리는 모노 효과음은 게임의 감쇠 설정과 함께 쓰세요. 공간의 잔향과 동시 재생 수, 최종 음량은 실제 레벨에서 정합니다. 같은 동작에 붙인 기존 효과음과 새 큐가 동시에 울리지 않는지도 확인하세요. 캐릭터가 사용하는 소켓 이름은 해당 스켈레톤에서 확인합니다.

## 포맷

48 kHz, 16비트 PCM WAV로 출력합니다. `sync_sample / 48000`은 파일 시작부터 동작의 기준점까지 걸리는 초입니다. 루프는 파일 전체를 반복합니다. WAV를 따로 수정했다면 체크섬이 달라지므로 수정본을 직접 가져오거나 새 팩을 생성하세요.

Epic의 [오디오 파일 가져오기](https://dev.epicgames.com/documentation/unreal-engine/importing-audio-files?lang=en-US), [애니메이션 노티파이](https://dev.epicgames.com/documentation/en-us/unreal-engine/animation-notifies-in-unreal-engine), [Sound Cue 노드 안내](https://dev.epicgames.com/documentation/unreal-engine/sound-cue-reference-for-unreal-engine?lang=en-US)를 참고하세요.
