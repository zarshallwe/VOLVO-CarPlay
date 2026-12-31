# -*- coding: utf-8 -*-
import os
wf = r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_final'

v = open(os.path.join(wf, 'src', 'voice.h'), encoding='utf-8').read().splitlines()
print('=== voice.h playOn / fill / add related lines ===')
for i, l in enumerate(v, 1):
    if any(k in l for k in ('playOn', 'rate', 'step', 'catmull', 'waveOutOpen', 'level', 'duck', 'env', '48000', '44100', 'want')):
        print(f'{i}: {l}')

s = open(os.path.join(wf, 'src', 'session.h'), encoding='utf-8').read().splitlines()
print('=== session.h ipodAudio / audioLatencies / audioFormats lines ===')
for i, l in enumerate(s, 1):
    if any(k in l for k in ('ipodAudio', 'audioFormats', 'audioLatencies', 'to.on', 'mic', 'AudioFeatures', 'AUDIO_FEATURES')):
        print(f'{i}: {l}')
