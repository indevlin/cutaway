# Building it

## From the source

```sh
git clone --recurse-submodules https://github.com/indevlin/cutaway.git
cd cutaway
scripts/build.sh --deps
```

The window, its look, Help and the debug log come from
[indevlin-appkit](https://github.com/indevlin/indevlin-appkit), in `vendor/indevlin-appkit`. In a
copy cloned without it, `git submodule update --init` fetches it.

`python3 run.py` runs it without building: with nothing after it the window, else a
command. It needs the packages that `--deps` installs, and Python 3.11 or later.

`scripts/build.sh` (Linux, macOS) and `scripts/build.ps1` (Windows) make one
application for the computer they run on. It's put in `dist/` once it has said the right
version, started a project and opened its window:

| | |
|---|---|
| `Cutaway-VERSION-linux`, `-windows.exe`, `-macos.app` | the application |
| `Cutaway-VERSION-PLATFORM.tar.gz` or `.zip` | the same with its licenses; on Linux also a menu entry and `install.sh` |
| `Cutaway-VERSION-PLATFORM.sha256` | checksums of both |

| Option | |
|---|---|
| `--deps`, `-Deps` | installs the Python packages it needs first |
| `--check`, `-Check` | runs the tests first |
| `--clean`, `-Clean` | empties `build/` and `dist/` first |
| `--no-archive`, `-NoArchive` | the application alone |
| `--install`, `-Install` | installs it for you as well: `~/.local/bin` on Linux, `~/Applications` on macOS, `%LOCALAPPDATA%\Programs` on Windows |
| `--prefix DIR`, `-Prefix DIR` | another folder to install in |

Python is `$PYTHON`, else the active virtual environment, else `python3` on PATH.
`packaging/about.py` has what is particular to Cutaway, and `packaging/app.spec` what
goes in the application. A Linux build runs where the system's C library is at least as new as on
the computer that built it.

## Checking a download

Beside the archives on the releases page is `Cutaway-VERSION.sha256`, with the checksum of
each. In the folder you downloaded them to:

```
sha256sum -c --ignore-missing Cutaway-VERSION.sha256
```

When there's a `Cutaway-VERSION.sha256.sig` too, it shows the list came from Indevlin. With
`signing/allowed_signers` from this repository:

```
ssh-keygen -Y verify -f signing/allowed_signers -I indevlin-vcs@indevlin.com \
    -n cutaway.release -s Cutaway-VERSION.sha256.sig < Cutaway-VERSION.sha256
```

## Releases on GitHub

`.github/workflows/release.yml` builds all three when a tag named for the version, such as
`20261217`, is pushed. It checks the tag against the `version` file and that main has it, runs the tests, builds
on Ubuntu 22.04, Windows and macOS (Apple silicon), and publishes a release with that
version's part of the changelog. If one of them fails nothing is published. Pushing the
tag again rebuilds it and replaces the files.

Only a tag on a commit that main has is built: one on a branch, or a tag main doesn't have,
stops before building. **Actions > Release > Run workflow** on the tag rebuilds it by hand.
The tests run on every push to dev, in `.github/workflows/tests.yml`.

It works with no secrets. With these, in **Settings > Secrets and variables > Actions**, it
does more:

| Secret | |
|---|---|
| `SIGNING_KEY` | signs the checksums: the private half, without a passphrase, of `signing/id_ed25519_signing.pub` |
| `DISCORD_WEBHOOK_URL` | posts a new release's part of the changelog there |

## The wiki

`.github/workflows/wiki.yml` copies the README, the changelog and `docs/` to the wiki when
they change on `main`. Edit them here, not there. GitHub makes a wiki's repository when its
first page is saved, so that has to be done by hand once: **Wiki > Create the first page**.
