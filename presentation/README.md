# 발표 화면

대규모 카테고리 분류 모델 설계 과제의 발표 화면입니다. HTML 파일 하나를 한 장씩 넘겨 봅니다. 표지와 목차 뒤에 다섯 챕터(하네스, 문제 정의, 해결 아키텍처, 배포 로드맵, 문제와 해결)가 이어지며, 모두 27장 81스텝입니다.

## 여는 법

`presentation/index.html`을 브라우저로 열면 됩니다. 글꼴, 그림, 스크립트가 파일 안에 모두 들어 있어 인터넷이나 서버가 필요 없고, 이 파일 하나만 따로 보내도 똑같이 보입니다.

* **넘기기**: `→`, `↓`, `Space`를 누르거나 휠을 한 번 굴리면 다음 스텝이 열립니다. 마지막 스텝 다음에는 다음 장으로 갑니다. `←`와 `↑`는 이전 스텝으로 돌아갑니다. `Home`은 표지, `End`는 마지막 화면입니다.
* **지금 자리**: 아래쪽에 장 번호가 있고, 스텝이 둘 이상인 장에는 스텝 표시가 함께 나옵니다.
* **질문을 받았을 때**: 위쪽 챕터 이름이나 목차를 누르거나, 주소 끝에 `#solution`처럼 붙이면 그 챕터의 첫 장으로 갑니다. 이름은 `harness`, `problem`, `solution`, `rollout`, `lessons`입니다. `#s20`처럼 장 번호로도 갈 수 있습니다.
* **작은 화면**: 휴대폰이나 좁은 창에서는 넘기지 않고 위에서 아래로 이어 읽습니다. 가로 1000px, 세로 560px 이상이면 한 장씩 넘기는 화면이 됩니다.
* **움직임 줄이기**: 운영체제에서 동작 줄이기를 켜 두면 움직임 없이 완성된 그림이 바로 보입니다.

## 다시 빌드하기

Node 22 이상이 필요합니다. 저장소 루트에서 실행합니다.

```sh
cd presentation
npm ci
npm run build
```

다음 가운데 하나를 고쳤다면 다시 빌드하고 `presentation/index.html`을 함께 커밋합니다.

* `presentation/src/`의 화면
* `presentation/data/bindings.json`의 수치 연결
* `docs/contracts/`의 계약 JSON이나 `docs/`의 설계서

숫자는 화면 코드에 직접 적지 않습니다. `bindings.json`이 계약과 설계서의 위치를 가리키고, 빌드가 그 값을 읽어 계산합니다. 위치를 찾지 못하면 빌드가 실패하고 기존 `index.html`은 그대로 남습니다. 같은 소스에서는 언제나 바이트까지 같은 파일이 나옵니다.

## 확인하기

저장소 루트에서 실행합니다. 첫 줄은 Node와 브라우저 없이 1초 안에 끝나고, 나머지는 실제 브라우저를 엽니다.

```sh
python3 -m unittest tests.test_presentation_data

(cd presentation && npm ci && npx playwright install chromium)
node scripts/verify_presentation.mjs
```

| 명령 | 하는 일 |
| --- | --- |
| `node scripts/verify_presentation.mjs` | 다섯 가지 화면 크기에서 30가지를 확인합니다. 1분 안팎이 걸립니다. |
| `node scripts/verify_presentation.mjs --only C03,C05` | 고른 항목만 확인합니다. |
| `node scripts/verify_presentation.mjs --shots <폴더>` | 스텝마다 PNG를 남깁니다. |
| `node scripts/verify_presentation.mjs --self-test` | 일부러 망가뜨린 34가지를 검증기가 잡는지 확인합니다. |

C23(성능)은 기기가 바쁘면 실패할 수 있습니다. 그때는 `--only C23`으로 그 항목만 다시 돌립니다.

## 폴더

| 위치 | 내용 |
| --- | --- |
| `index.html` | 빌드 결과. 직접 고치지 않습니다. |
| `data/bindings.json` | 화면 수치와 그 값을 읽어 올 위치, 수치가 아닌데 숫자가 들어간 말의 목록 |
| `scripts/build.mjs` | 수치 계산, 장 그리기, 글꼴 줄이기, 한 파일로 묶기 |
| `src/scenes/` | 장별 글과 배치 |
| `src/media/` | 그림과 차트 |
| `src/styles/`, `src/main.js` | 모양, 넘기기, 움직임 |

글꼴과 도구의 라이선스는 [THIRD_PARTY.md](THIRD_PARTY.md)에 있습니다.
