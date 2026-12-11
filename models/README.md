# On-device speech models (A6)

The phone downloads each language's model once, from our own server, and checks it against
`SHA256SUMS` before use. The model files are not kept in git: run `models/fetch.sh` to download
them here (pinned to one revision, checked by hash).

| Folder | What | Source | Licence |
| --- | --- | --- | --- |
| `asr/hi/` | Hindi speech recognition: streaming Zipformer transducer, 320 ms chunks, int8 (encoder, decoder, the Hindi joiner, tokens), about 28 MB, for sherpa-onnx's `OnlineRecognizer` (16 kHz, 80 features, greedy search). Its output carries a `<hi>` tag to strip. | [Henil1/indic-lekhan](https://huggingface.co/Henil1/indic-lekhan), revision `d13a34654cf84f5db266d3e36737f9f22e1183f4` | CC BY 4.0. Credit: "indic-lekhan" by Henil1; trained on AI4Bharat IndicVoices, Kathbath and Shrutilipi (CC BY 4.0). The app's About screen must show this credit. |
| `vad/` | Silero voice activity detection, for sherpa-onnx's VAD | [k2-fsa/sherpa-onnx release asr-models](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) | MIT (Silero VAD) |

Chosen on 11 December 2026 without measuring it on our own recordings (decision D8 in
docs/ANDROID_APP.md): its card reports a Hindi WER of about 16% on conversational speech, but
nothing on spoken numbers. Measure it on recorded turns before a group relies on it.
