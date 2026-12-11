#!/usr/bin/env bash
# Download the on-device speech models (models/README.md) and check them against SHA256SUMS.
set -euo pipefail
cd "$(dirname "$0")"
REV=d13a34654cf84f5db266d3e36737f9f22e1183f4
mkdir -p asr/hi vad
for f in encoder.int8.onnx decoder.int8.onnx joiner-hi.int8.onnx tokens.txt; do
  curl --proto '=https' --tlsv1.2 -sSL --fail -o "asr/hi/$f" "https://huggingface.co/Henil1/indic-lekhan/resolve/$REV/320ms/$f"
done
curl --proto '=https' --tlsv1.2 -sSL --fail -o vad/silero_vad.onnx https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx
shasum -a 256 -c SHA256SUMS
