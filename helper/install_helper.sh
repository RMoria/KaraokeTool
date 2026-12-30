#!/usr/bin/env bash
# KaraokeTool helper for Linux (v1.0.135), the simple one: the processor
# only, through the web site, no memory checks and no extra lanes.
#   bash install_helper.sh              install (from the web installer)
#   bash install_helper.sh /update DIR  update from the program in DIR
#   bash install_helper.sh /remove      remove it (and revoke its key)
# The folder: $KT_HOME, else ~/.local/share/KaraokeToolHelper.
set -u
HELPER_VERSION="1.0.365"
UPDATE=""
[ "${1:-}" = "/update" ] && UPDATE=1
SRC="${2:-}"
HOME_DIR="${KT_HOME:-$HOME/.local/share/KaraokeToolHelper}"
APP="$HOME_DIR/app"
VENV="$APP/venv"
PY="$VENV/bin/python"
CPU_TORCH="https://download.pytorch.org/whl/cpu"
UNIT="karaoketool-helper.service"

if [ "${1:-}" = "/remove" ]; then
    # v1.0.134: the helper off this computer - its key revoked on the web
    # site first, then the service and its folder (ffmpeg and uv stay)
    if [ -x "$PY" ]; then
        "$PY" "$APP/tools/helper.py" --leave-web \
            && echo "The key is revoked on the web site." \
            || echo "Note: the web site did not answer; revoke the key there by hand."
    fi
    systemctl --user disable --now "$UNIT" 2>/dev/null || true
    rm -f "$HOME/.config/systemd/user/$UNIT"
    systemctl --user daemon-reload 2>/dev/null || true
    pkill -f "$APP/tools/helper.py" 2>/dev/null || true
    rm -rf "$HOME_DIR"
    echo "The helper is removed from this computer."
    exit 0
fi

mkdir -p "$HOME_DIR/logs"
LOG="$HOME_DIR/logs/install_helper.log"
[ -f "$LOG" ] && mv -f "$LOG" "$HOME_DIR/logs/install_helper_previous.log"
exec > >(tee -a "$LOG") 2>&1
echo "KaraokeTool helper - install_helper.sh $HELPER_VERSION ${1:-} - $(date)"
echo "Folder: $HOME_DIR"

fail() {
    echo "FAILED: $*"
    echo "The log is in $LOG"
    rm -f "$HOME_DIR/installing.lock"
    exit 1
}

if [ "$(id -u)" = "0" ] && [ -n "${SUDO_USER:-}" ]; then
    # v1.0.136: started with sudo - the helper belongs to the user
    fail "start this without sudo: bash $0 (it asks for sudo itself)"
fi
# v1.0.136: a helper takes work only with at least 7 GB of memory, and
# needs about 10 GB on disk (environment and models)
RAM_KB=$(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)
if [ "${RAM_KB:-0}" -gt 0 ] && [ "$RAM_KB" -lt $((7 * 1024 * 1024)) ]; then
    fail "this computer has $((RAM_KB / 1024)) MB of memory; a helper needs at least 7 GB"
fi
FREE_KB=$(df -Pk "$HOME_DIR" | awk 'NR==2 {print $4}')
if [ "${FREE_KB:-0}" -lt $((10 * 1024 * 1024)) ]; then
    fail "only $((FREE_KB / 1024)) MB free in $HOME_DIR; a helper needs about 10 GB"
fi
date > "$HOME_DIR/installing.lock"
if [ -z "$SRC" ]; then
    SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fi
[ -f "$SRC/KaraokeTool.py" ] || fail "no KaraokeTool in $SRC"
grep -q "HELPER_VERSION = \"$HELPER_VERSION\"" "$SRC/modules/__init__.py" \
    || fail "the program in $SRC is not version $HELPER_VERSION"

# ffmpeg and curl (once; asks for the password of sudo). v1.0.136: a
# live CD of Ubuntu 26.10 has no curl.
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1 \
        || ! command -v curl >/dev/null 2>&1; then
    echo "Installing ffmpeg and curl (sudo)..."
    sudo add-apt-repository -y universe >/dev/null 2>&1 || true
    sudo apt-get update && sudo apt-get install -y ffmpeg curl \
        || fail "ffmpeg/curl"
fi

# Python 3.13 through uv (not the system's Python). v1.0.136: uv keeps
# no cache (a live CD keeps everything in memory)
export PATH="$HOME/.local/bin:$PATH"
export UV_NO_CACHE=1
if ! command -v uv >/dev/null 2>&1; then
    echo "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh || fail "uv"
    export PATH="$HOME/.local/bin:$PATH"
fi
uv python install 3.13 || fail "Python 3.13"

# The program
mkdir -p "$APP"
EXCLUDE=(venv venv_separator models input output cache logs config
         _to_delete __pycache__ .git kt_work kt_data kt_code
         nakijken updates beheer archief web data karaokevideo)
if command -v rsync >/dev/null 2>&1; then
    args=()
    for name in "${EXCLUDE[@]}"; do args+=(--exclude "/$name"); done
    rsync -a --delete "${args[@]}" --exclude "__pycache__" "$SRC/" "$APP/" \
        || fail "copying the program"
    # v1.0.216: the owner's folders an earlier copy took along go again
    for name in nakijken updates beheer archief web data; do
        rm -rf "${APP:?}/$name"
    done
    rm -rf "${APP:?}/docs/verslagen" "${APP:?}/tools/karaokevideo"
else
    args=()
    for name in "${EXCLUDE[@]}"; do args+=(--exclude "./$name"); done
    (cd "$SRC" && tar "${args[@]}" --exclude "__pycache__" -cf - .) \
        | (cd "$APP" && tar -xf -) || fail "copying the program"
fi
rm -rf "$APP/helper/kt_data" "$APP/helper/kt_code"

# The environment: the processor's PyTorch, never the card's
[ -x "$PY" ] || uv venv --seed --python 3.13 "$VENV" || fail "venv"
uv pip install --python "$PY" "torch<2.9" "torchaudio<2.9" \
    --index-url "$CPU_TORCH" || fail "PyTorch"
# v1.0.136 (the laptop's live CD ran out of room on PySide6): no window
# here, so no Qt and no test tools
grep -v -i -E "^(PySide6|pytest)" "$APP/requirements.txt" > "$HOME_DIR/requirements_linux.txt"
uv pip install --python "$PY" -r "$HOME_DIR/requirements_linux.txt" || fail "requirements"
uv pip install --python "$PY" "torch<2.9" "torchaudio<2.9" whisperx \
    "demucs>=4.1" "av>=11,<19" --extra-index-url "$CPU_TORCH" \
    --index-strategy unsafe-best-match \
    || echo "Note: WhisperX or Demucs failed; the helper takes fewer rounds."
uv pip install --python "$PY" rapidocr-onnxruntime "rapidocr>=3.4" \
    || echo "Note: the text reader failed; no rounds that read videos."
# v1.0.149 (E.13): PARSeq, a text reader built otherwise than rapid
# v1.0.344: with a huggingface-hub WhisperX and transformers can use
uv pip install --python "$PY" "onnxtr[cpu]" "huggingface-hub<1.0" \
    || echo "Note: PARSeq failed; this helper does not take part in E.13."

"$PY" "$APP/tools/helper.py" --check --lanes cpu
"$PY" "$APP/tools/helper.py" --installed "$HELPER_VERSION"

# Started by systemd, after the computer starts too
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/$UNIT" <<UNITFILE
[Unit]
Description=KaraokeTool helper $HELPER_VERSION
After=network-online.target

[Service]
WorkingDirectory=$HOME_DIR
Environment=KT_HOME=$HOME_DIR
ExecStart=$PY $APP/tools/helper.py --headless --lanes cpu
Restart=always
RestartSec=30
Nice=10

[Install]
WantedBy=default.target
UNITFILE
rm -f "$HOME_DIR/installing.lock" "$HOME_DIR/reinstall.flag" \
    "$HOME_DIR/repair.flag"
if systemctl --user daemon-reload 2>/dev/null; then
    systemctl --user enable "$UNIT"
    systemctl --user restart "$UNIT"
    loginctl enable-linger "$USER" 2>/dev/null || true
    echo "The helper runs (systemctl --user status $UNIT; log: $HOME_DIR/logs)."
    echo "To remove it: bash $APP/helper/install_helper.sh /remove"
else
    nohup "$PY" "$APP/tools/helper.py" --headless --lanes cpu \
        >> "$HOME_DIR/logs/helper_nohup.log" 2>&1 &
    echo "The helper runs in the background (no systemd here)."
fi
exit 0
