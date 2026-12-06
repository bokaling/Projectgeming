#!/usr/bin/env bash
# StoryForge setup: system tools, Python packages, voices and models. Safe to run again: fast when done.
#   bash tools/setup_env.sh
# Everything comes from reachable free sources: apt, PyPI and GitHub releases. No API keys.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "🔧 Step 1/4: system tools (FFmpeg, espeak-ng, Mesa OpenGL for CPU drawing)"
need=()
command -v ffmpeg >/dev/null || need+=(ffmpeg)
command -v espeak-ng >/dev/null || need+=(espeak-ng)
ldconfig -p 2>/dev/null | grep -q libEGL_mesa || need+=(libegl1 libegl-mesa0 libgl1-mesa-dri libgbm1)
if ((${#need[@]})); then
  if command -v apt-get >/dev/null; then
    sudo=""; [ "$(id -u)" = 0 ] || sudo="sudo"
    $sudo apt-get update -qq && $sudo apt-get install -y -qq "${need[@]}" >/dev/null
  else
    echo "❌ Missing: ${need[*]}. Install them with your package manager, then run this again."; exit 1
  fi
fi
echo "   ✅ ffmpeg, espeak-ng, OpenGL"

echo "🐍 Step 2/4: Python packages"
python -m pip install -q -r requirements.txt -r requirements-dev.txt
python -m pip install -q -r requirements-cad.txt \
  || echo "   ⚠️ build123d (CAD parts) did not install: objects use the built-in shapes instead."
echo "   ✅ packages"

echo "🗣️ Step 3/4: voices and models (GitHub releases, once, into cache/)"
python -m storyforge.models
python tools/fetch_assets.py || echo "   ⚠️ Some CC0 model packs did not download: objects use their built-in stand-ins."

echo "🧪 Step 4/4: 3D check (draws one small frame on the CPU)"
STORYFORGE_FORCE_CPU=1 python -c "
from storyforge.world import video
r, size, _ = video.make_renderer((64, 64)); r.release(); print('   ✅ OpenGL works:', size)"
echo "🎉 Setup done. Tests: python -m pytest -q -n auto · Make a video: /make-video <topic>"
