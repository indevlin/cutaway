# Third-party notices

Cutaway is under the [MIT License](LICENSE). It uses these, each under its own license,
and a built binary contains them.

| Component | License | Used for |
|---|---|---|
| NumPy, SciPy | BSD 3-Clause | pictures and sound |
| OpenCV (opencv-python-headless) | Apache 2.0; its package contains FFmpeg libraries, LGPL 2.1 | camera moves, cut-outs |
| Pillow | MIT-CMU | words and cards |
| PyYAML | MIT | project and scene files |
| Rich | MIT | help in the terminal |
| markdown-it-py, mdurl | MIT | the Help window |
| Pygments | BSD 2-Clause | a dependency of Rich |
| Textual and its dependencies | MIT | the terminal interface |
| Qt for Python (PySide6, Shiboken) and Qt | LGPL 3 | the window |
| Python | PSF License | built binaries |

Two things Cutaway runs are separate programs, and aren't in it: `ffmpeg`, which you install
yourself, and the speech model, which `scripts/install-voices.sh` downloads into an
environment of its own (Qwen3-TTS, Apache 2.0).

## Fonts

Barlow Condensed, Saira Stencil One, Share Tech Mono and Tilt Neon are under the SIL Open
Font License 1.1. Their licenses are beside them in `src/cutaway/fonts/`.

## Qt and FFmpeg under the LGPL

Qt and Qt for Python are used unmodified, under the LGPL 3, and OpenCV's FFmpeg libraries
under the LGPL 2.1. The texts are in
[licenses/](licenses/), which is in every archive beside the binary.

Anyone may replace those libraries with their own build of them. The whole source of
Cutaway is public, `packaging/` has the build's instructions, and the libraries are
installed with pip, so `scripts/build.sh` makes the same binary with whichever version of
them is installed.
