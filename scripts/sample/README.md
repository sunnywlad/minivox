# A recording to check the engine

French, then English, then French again, with nobody's private dictation in it:

- French: synthetic voice, Piper `fr_FR-siwis-medium`, trained on the
  [SIWIS corpus](https://datashare.is.ed.ac.uk/handle/10283/2353) (CC BY 4.0).
- English: John F. Kennedy's inaugural address, 1961, public domain, as in whisper.cpp.

`python scripts/bench.py run scripts/sample` dictates it through the real loop.
