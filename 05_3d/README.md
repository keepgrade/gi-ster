# 05_3d — THE TIE (Blender)

"도복을 여미고 띠를 매는" 3D 장면을 Blender로 만드는 폴더예요.

> 현재 홈페이지 히어로는 확정 로고(`04_design/logo/gi-ster-emblem-space.png`) 그림을 그대로 쓰는 2.5D 스크롤이에요. 이 폴더는 실제 띠 매기 동작이 필요할 때 쓰는 대안이에요. 스타일은 `--style real | toon | ink`, 도복은 `--gi white | blue | tkd`.

## 파일
| 파일 | 내용 |
| --- | --- |
| `build_gi.py` | 도복·띠·조명·카메라를 만드는 Blender 스크립트. 스크롤 진행도(p)마다 형태를 계산해서 프레임을 렌더 |
| `gi_ster_tie.blend` | Blender에서 바로 열어 조명·재질·카메라를 손볼 수 있는 장면 (p=0.8 상태) |
| `to_webp.py` | 렌더한 PNG를 홈페이지용 WebP로 변환 |
| `renders/` | 렌더 원본 PNG (git에 올리지 않음) |

## 다시 렌더하는 법 (저장소 루트에서)
```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b -P 05_3d/build_gi.py -- --mode test --aspect desktop
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b -P 05_3d/build_gi.py -- --mode full --aspect desktop --frames 120
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b -P 05_3d/build_gi.py -- --mode full --aspect mobile --frames 120
python 05_3d/to_webp.py
```
- 데스크톱 1600×900, 모바일 720×1280, 배경 투명. 프레임 하나에 약 8~10초 (EEVEE, GeForce MX450 기준).
- `--engine cycles --samples 64` 로 바꾸면 더 사실적이지만 몇 배 느려요.

## 장면 구성
- **도복**: 각진 단면(superellipse), 두께(Solidify), 직조 질감(bump), 천 처짐과 띠를 조였을 때 생기는 주름.
- **깃**: 더 두껍고 밝은 밴드, 안쪽에 청색 테이프(열려 있을 때만 보임).
- **띠**: 사각 단면을 경로를 따라 쓸어 만든 두께 있는 띠. 끝에서 7~20cm 구간이 빨간 랭크 바.
- **조명**: 따뜻한 키 라이트 + 차가운 림 라이트 2개 + 필 + 탑. AgX 톤.
- **카메라**: 웹 시안과 같은 경로. 가까워질수록 피사계 심도가 얕아짐.

## 다음 단계 (실사 수준으로 가려면)
- 3D 아티스트가 Marvelous Designer 등으로 실제 도복 패턴을 시뮬레이션하고 Blender로 가져오기.
- 띠 매듭은 실제 매는 과정을 키프레임 애니메이션으로.
- Cycles로 최종 렌더.
