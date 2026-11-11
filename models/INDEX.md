# Models

## Whisper small (multilingual), whisper.cpp GGML format

- Files: `ggml-small.bin.part-00` ... `part-05` (split into 90 MB parts for GitHub's 100 MB file limit)
- Rejoin: `cat assets/models/ggml-small.bin.part-* > work/ggml-small.bin`
- Verify: `sha256sum work/ggml-small.bin` must equal `1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b` (487,601,967 bytes, identical to the official whisper.cpp release)
- Licence: MIT (OpenAI Whisper weights, whisper.cpp conversion)
- Languages: multilingual (set `language="en"` or `"fr"`)

Use:
```python
# pip install --break-system-packages pywhispercpp
from pywhispercpp.model import Model
m = Model("work/ggml-small.bin", token_timestamps=True, max_len=1, split_on_word=True,
          language="en", print_realtime=False, print_progress=False)
for s in m.transcribe("work/audio_16k_mono.wav"):   # 16 kHz mono WAV
    print(s.t0 / 100, s.t1 / 100, s.text)          # t0/t1 are in centiseconds; one word per segment
```
Tested: a 6 s clip transcribes in ~8 s on CPU with word-level timings; numbers come out as digits ("500 calls"). Always correct words against the script.
