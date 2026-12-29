# Patrick Live

A recovered Python voice assistant for an existing Linux Mint Cinnamon Patrick installation. It supports a wake phrase, follow-up requests, interrupted replies, app and media controls, local Ollama generation, and optional web lookup and speech.

## Usage

Use the normal desktop user account, an existing Patrick service, the speech environment at `~/patrick-env`, and an installed Ollama model named `patrick`.

    /usr/bin/python3 PatrickLive.py test
    /usr/bin/python3 PatrickLive.py check
    /usr/bin/python3 PatrickLive.py install
    /usr/bin/python3 PatrickLive.py rollback

The recovered standalone source is preserved with privacy-only changes. The installers in `legacy/` are earlier overlay and transcript upgrades for older Patrick scripts; do not run them on top of Patrick Live without checking compatibility.

Recovery verification: the built-in offline command, follow-up, speech splitting and endpoint tests passed. Hardware/service behavior has not been tested.

## Privacy

The running assistant listens locally and voice is not authentication. Stop the service with `systemctl --user stop patrick` for privacy. Online search and online text-to-speech can send queries or reply text to third-party providers; they can be disabled in settings.

## Source and licensing

Recovered project source; no explicit license was present in the recovered files. No new license is granted by this publication. External dependencies remain separate and subject to their own terms. No third-party packages or binaries are bundled.

Public recovery adjustments: use the system default microphone and remove personal name/prompt customization. The untouched original remains in the private recovery backup.
