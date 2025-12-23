#!/usr/bin/env bash
set -euo pipefail

if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew is required. Install from https://brew.sh"
  exit 1
fi

if ! command -v java >/dev/null 2>&1; then
  echo "Installing Temurin 17..."
  brew install --cask temurin
fi

ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
mkdir -p "$ANDROID_HOME"

if [ ! -d "$ANDROID_HOME/cmdline-tools/latest" ]; then
  echo "Installing Android command-line tools..."
  brew install --cask android-commandlinetools
  mkdir -p "$ANDROID_HOME/cmdline-tools"
  if [ -d "/opt/homebrew/share/android-commandlinetools" ]; then
    cp -R /opt/homebrew/share/android-commandlinetools "$ANDROID_HOME/cmdline-tools/latest"
  elif [ -d "/usr/local/share/android-commandlinetools" ]; then
    cp -R /usr/local/share/android-commandlinetools "$ANDROID_HOME/cmdline-tools/latest"
  fi
fi

export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"

echo "Accepting licenses..."
yes | sdkmanager --licenses >/dev/null

echo "Installing SDK packages..."
sdkmanager \
  "platform-tools" \
  "platforms;android-34" \
  "build-tools;34.0.0"

echo "Android SDK installed in: $ANDROID_HOME"
echo "Add to your shell profile:"
echo "export ANDROID_HOME=\"$ANDROID_HOME\""
echo "export PATH=\"$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:\$PATH\""
