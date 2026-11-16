# Native macOS app

The native client is a SwiftUI app. It starts `src/native_backend.py` as a private Python child process and talks to it over newline-delimited JSON on stdin/stdout. It does not open a browser or listen on a network port.

## Install for daily use

Install Python dependencies in the project's `.venv` as described in the root README, then install a stable app copy in `~/Applications`:

```sh
./scripts/install_macos_app.sh
```

On first launch, choose the project folder containing `app.py`, `src/`, and `.venv/`. The workspace path is saved in the app's preferences so later launches and the login item can find the Python helper after the app is installed outside the checkout. To switch later, choose **Settings → Choose Workspace**. Existing `library/`, `jobs/`, and `runs/` data stay in that workspace.

In **Settings → App startup**, enable **Open Class Knowledge when I sign in** to register the installed app as a macOS login item. macOS opens it after sign-in; it does not run before a user signs in. Processing runs while the app is open, and unfinished tasks are recovered into **Later** if the app quits or macOS restarts.

## Local text-to-speech

Kokoro and Piper are included in `requirements.txt`. Open a processed lecture's slide, click **Speak**, and choose **Install natural voices (Kokoro)** for natural English or Mandarin narration. The one-time download installs about 400 MB into the ignored `models/kokoro/` directory. **Kokoro · Heart · US English** is the initial selection when installed; other US English, British English, and Mandarin voices are available. Select a voice matching the displayed text, then **Generate and play**. The PDF reader offers the same controls. Generation runs entirely offline through `sherpa-onnx`, which supports the existing Python 3.9 environment. See the [model documentation](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html).

Piper remains available as a smaller alternative and for additional languages. **Install English voice** installs `en_US-lessac-medium` into `models/piper/`. Existing Piper users can install Kokoro from the same popover. Starting speech on any slide continues automatically through the following slides with the same voice. Each slide advances only when its audio finishes; pausing holds the current slide. Use **Stop narration** beside **Speak** to end playback, or change slides, note language, or voice. Leaving the reader or a generation/playback error also ends the sequence. The last slide stops without looping. Restart the app after updating dependencies or the backend.

You can also install voices manually from the repository root:

```sh
source .venv/bin/activate
python -m piper.download_voices en_US-lessac-medium --download-dir models/piper
# View the available models and pick a matching voice for translated notes:
python -m piper.download_voices
```

Each voice must have both its `.onnx` weights and matching `.onnx.json` configuration file. Models appear in the picker when the popover is reopened. The first voice download needs internet; subsequent speech generation uses local computation and no remote API. For a fresh clone, install the Python requirements and download the voice again because the `models/` directory is excluded from Git.

## Build and run from this checkout

To build a checkout `.app` in the temporary build cache without installing it, run:

```sh
./scripts/build_macos_app.sh
open "${TMPDIR:-/private/tmp}/class-knowledge-native-build/Class Knowledge.app"
```

The checkout build is labeled **Class Knowledge Dev** and uses separate macOS preferences. The installed daily-use app remains **Class Knowledge**.

The installer accepts `CLASS_KNOWLEDGE_INSTALL_DIR` to choose a different destination. Use `--no-open` to install without launching, which is useful for verification:

```sh
CLASS_KNOWLEDGE_INSTALL_DIR=/tmp/class-knowledge-apps ./scripts/install_macos_app.sh --no-open
```

Full Xcode is not installed in the current environment, so the Swift package is built with SwiftPM and the installed Command Line Tools SDK. See [`PLAN.md`](PLAN.md) for the implementation scope and verification record.
