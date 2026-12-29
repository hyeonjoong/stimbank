# stimbank

실험에 쓴 소리를 다시 만들 수 있게 등록하는 공용 등록소입니다. 레시피를 공유하면 누구나 같은 소리를 만들고, 표기대로 소리가 나는지 확인할 수 있습니다.

[등록소 열기](https://hyeonjoong.github.io/stimbank/) | [스튜디오](https://hyeonjoong.github.io/stimbank/#/new) | [허깅페이스](https://huggingface.co/spaces/jjjooong/stimbank) | [기획서](docs/planning.ko.md) | [English](README.md)

## 무엇을 해결하나

논문은 소리를 한 문장으로 적습니다. "왼쪽 귀에 250 Hz, 오른쪽 귀에 253 Hz, 60 dB SPL" 같은 식입니다. 다른 연구실은 나머지를 추측해서 만듭니다. stimbank는 문장이나 음원 파일 대신 작은 JSON 레시피를 저장합니다.

- 어디서나 같은 샘플: 파이썬과 브라우저가 같은 WAV 파일을 바이트 단위까지 똑같이 만듭니다.
- 같은 소리는 같은 ID: 내용으로 ID를 계산하므로, 두 논문이 같은 소리를 썼는지 바로 드러납니다.
- 주장은 측정으로 확인: "3 Hz 비트"라고 적었으면 실제 소리에서 3 Hz가 나와야 등록됩니다.
- 빈칸은 빈칸으로: 논문에 적힌 것과 못 찾아서 가정한 것을 나눠 보여 줍니다.

첫 버전에는 22개가 있습니다. 공개 논문 10편에서 복원한 소리 19개와 기준 신호 3개입니다.

## 쓰는 법

브라우저에서는 찾아서 듣고 WAV로 받으면 됩니다. 파이썬 3.10 이상에서는 이렇게 씁니다.

```bash
pip install git+https://github.com/hyeonjoong/stimbank
stimbank list pink sleep
stimbank render jirakittayakorn-2018-binaural-3hz
```

가지고 있는 WAV가 인용한 논문의 소리와 같은지도 확인할 수 있습니다.

```bash
stimbank verify jirakittayakorn-2018-binaural-3hz my-beat.wav --ignore-duration
```

## 소리 등록하기

[스튜디오](https://hyeonjoong.github.io/stimbank/#/new)에서 만들고 들어 본 뒤, 버튼을 누르면 내용이 채워진 GitHub Pull Request 화면이 열립니다. 설치할 것은 없습니다.

## 한계

- 등록은 "이 소리를 썼다"는 기록입니다. 효과가 있다는 뜻이 아니며 의학적 조언도 아닙니다.
- 파일에는 음압 정보가 없습니다. 귀에 닿는 크기는 음압계로 맞춰야 합니다.
- 논문 본문을 기준으로 복원했고 보충자료는 모두 확인하지 못했습니다. "못 찾음"이 "공개하지 않음"을 뜻하지는 않습니다.
- 지금은 합성한 톤, 잡음, 클릭만 다룹니다. 음악, 말소리, 녹음은 넣을 수 없습니다.

코드는 MIT, 등록 항목은 CC0입니다.
