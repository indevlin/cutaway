# Problems and bug reports

## A log to send with a report

Start Cutaway with `--debug` and it writes down everything it does, in a file you can
send with a bug report:

```sh
cutaway --debug render bar/wake-up
cutaway --debug                       # the window
```

`--debug=FILE` picks the file, as in `cutaway --debug=~/cutaway.log render bar/wake-up`. `--debug` can go anywhere on the line. It says where the file is when it starts and
again when it ends. Without a file name, it's a new file each time, named for the date
and time, in the logs folder:

| System | Logs folder |
|---|---|
| Linux | `~/.local/share/cutaway/logs/` |
| Windows | `%LOCALAPPDATA%\Cutaway\logs\` |
| macOS | `~/Library/Application Support/Cutaway/logs/` |

`CUTAWAY_DEBUG=1` in the environment does the same as `--debug`, and
`CUTAWAY_DEBUG=FILE` the same as `--debug=FILE`. That's useful for the binary
when it's opened from a desktop menu.

### What's in it

- the version, the system, the command and the folder it ran in
- everything printed, on the screen or in the window's log panes
- every program it runs, such as ffmpeg or ssh, with what it was given and how it ended
- every web address it opens, and the answer's status
- errors, with the full traceback
- in the window: buttons pressed, menu choices, tabs, and windows opened and closed

### What's never in it

Before anything is written, credentials are replaced by `[hidden]`:

- a password you type in, in the window, the terminal interface or at a prompt
- the value of any environment variable whose name means a credential: one with
  PASSWORD, TOKEN, SECRET, KEY, AUTH, WEBHOOK, SESSION or COOKIE in it
- a password in an address (`sftp://ann:…@host`), and tokens and keys in an
  address's query
- `Authorization`, `Cookie` and API-key headers, and Bearer tokens
- Discord webhook addresses, private keys, and GitHub, Hugging Face, Slack, AWS and
  OpenAI token shapes
- `password = …`, `token: …` and the like, wherever they're printed

What you type into the window's fields is never recorded, only which button was pressed.
Commands the window runs for you, such as a render, write to the same file.

The log stays on your computer until you send it. It's plain text, so read it
first if you like.

## Where to report

- **Discord:** [discord.indevlin.com](https://discord.indevlin.com), with the log attached
- **GitHub:** [github.com/indevlin/cutaway/issues](https://github.com/indevlin/cutaway/issues)
- **Email:** support@indevlin.com

Say what you did, what you expected, and what happened instead, with the version
(`cutaway --version`) and your system.

## Disclaimer

Also in the file DISCLAIMER beside the program's source.

Cutaway is provided "as is", without warranty of any kind, express or implied, including the warranties of merchantability, fitness for a particular purpose and non-infringement. In no event shall Indevlin, LLC or the authors be liable for any claim, damages or other liability, including loss of data, work or income, arising from the use of or inability to use Cutaway, whether in an action of contract, tort or otherwise. You are responsible for having the rights to the pictures, recordings, voices and music you use, for the films you publish, and for following the terms of any service you upload them to.

Cutaway is open source, under the MIT License, in the file LICENSE beside the program's source.
