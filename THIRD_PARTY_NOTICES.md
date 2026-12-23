# 함께 쓰는 라이브러리의 라이선스

AI Battery는 [MIT License](LICENSE)입니다. (Copyright (c) 2026 ADER) 설치 파일에는 아래 프로그램이 함께 들어가며, 각각 자기 라이선스를 따릅니다.

| 이름 | 쓰는 곳 | 라이선스 | 전문 (설치 폴더의 `licenses`) |
|---|---|---|---|
| [pystray](https://github.com/moses-palmer/pystray) | 트레이 아이콘과 메뉴 | LGPL-3.0 | `pystray-COPYING.LGPL.txt`, `pystray-COPYING.txt` |
| [Pillow](https://github.com/python-pillow/Pillow) | 게이지 그림 | MIT-CMU | `Pillow-LICENSE.txt` (Pillow에 든 라이브러리 포함) |
| [six](https://github.com/benjaminp/six) | pystray가 씀 | MIT | `six-LICENSE.txt` |
| [Python](https://www.python.org) | 앱을 실행 | PSF-2.0 | `Python-LICENSE.txt`, `Python-included-software.txt` (OpenSSL 등) |
| [Tcl/Tk](https://www.tcl-lang.org) | 창 | TCL/TK | `Tcl-Tk-license.terms.txt` |
| [PyInstaller](https://pyinstaller.org) | 실행 파일 만들기 | GPL-2.0-or-later, 만든 앱에는 적용하지 않는 예외 있음 | `PyInstaller-COPYING.txt` |

전문은 설치한 뒤 `%LOCALAPPDATA%\Programs\AI Battery\licenses`에서 볼 수 있습니다. `packaging/build.py`가 빌드에 쓴 버전의 것을 모아 넣습니다.

## pystray를 바꿔 쓰려면

pystray는 고치지 않고 그대로 씁니다. LGPL-3.0에 따라 pystray를 고친 것으로 바꿔 쓸 수 있습니다. [AI Battery 소스](https://github.com/addy-x/ai-battery)를 받아 원하는 pystray를 설치하고 `packaging/build.py`로 다시 빌드하면 됩니다. pystray의 소스는 [PyPI](https://pypi.org/project/pystray/)에 있습니다.
