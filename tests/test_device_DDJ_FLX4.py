import importlib.util
import sys
import types
from pathlib import Path


def module(name):
    value = types.ModuleType(name)
    sys.modules[name] = value
    return value


calls = {
    "out": [],
    "notes": [],
    "grid": {},
    "volume": [],
    "channel_volume": [],
    "filter": [],
    "selected": 0,
    "muted": set(),
    "playing": False,
    "recording": False,
    "loop": 0,
}

channels = module("channels")
channels.selectedChannel = lambda **kwargs: calls["selected"]
channels.channelCount = lambda global_count=False: 16
channels.getGridBit = lambda index, pos, global_index=False: calls["grid"].get((index, pos), 0)
channels.setGridBit = lambda index, pos, value, global_index=False: calls["grid"].__setitem__((index, pos), value)
channels.midiNoteOn = lambda index, note, velocity: calls["notes"].append((index, note, velocity))
channels.isChannelMuted = lambda index, global_index=False: index in calls["muted"]
channels.muteChannel = lambda index, value=-1, global_index=False: calls["muted"].remove(index) if index in calls["muted"] else calls["muted"].add(index)
channels.selectOneChannel = lambda index, global_index=False: calls.__setitem__("selected", index)
channels.getChannelName = lambda index, global_index=False: "Channel %d" % index
channels.getRecEventId = lambda index, global_index=False: index + 100
channels.setChannelVolume = lambda *args: calls["channel_volume"].append(args)

device = module("device")
device.isAssigned = lambda: True
device.midiOutMsg = lambda message: calls["out"].append(message)
device.setHasMeters = lambda: None

general = module("general")
general.undo = lambda: None
general.processRECEvent = lambda event_id, value, flags: calls["filter"].append((event_id, value, flags))

midi = module("midi")
midi.PIM_FollowGlobal = 2
midi.PIM_None = 0
midi.FPT_Metronome = 110
midi.FPT_Jog = 111
midi.REC_Chan_FCut = 2
midi.REC_MIDIController = 1234
midi.FromMIDI_Max = 65536
midi.widMixer = 1
midi.widChannelRack = 2

mixer = module("mixer")
mixer.isTrackMuted = lambda index: False
mixer.getTrackPeaks = lambda index, mode: 0.5
mixer.getSongStepPos = lambda: 0
mixer.setTrackVolume = lambda *args: calls["volume"].append(args)
mixer.setEqGain = lambda *args: None
mixer.muteTrack = lambda index: None

patterns = module("patterns")
patterns.patternNumber = lambda: 1
patterns.jumpToPattern = lambda index: None

transport = module("transport")
transport.isPlaying = lambda: calls["playing"]
transport.getLoopMode = lambda: calls["loop"]
transport.isRecording = lambda: calls["recording"]
transport.start = lambda: calls.__setitem__("playing", True)
transport.stop = lambda: calls.__setitem__("playing", False)
transport.record = lambda: calls.__setitem__("recording", not calls["recording"])
transport.setSongPos = lambda position: None
transport.globalTransport = lambda *args: None
transport.setLoopMode = lambda: None

ui = module("ui")
ui.isMetronomeEnabled = lambda: False
ui.setHintMsg = lambda message: None
ui.jog = lambda value: None
ui.enter = lambda: None
ui.showWindow = lambda index: None

script_path = Path(__file__).resolve().parents[1] / "device_DDJ-FLX4.py"
spec = importlib.util.spec_from_file_location("ddj", str(script_path))
ddj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ddj)

assert ddj.verifier_adresses_midi() == []
assert ddj.pad_position(0, 4) == (0, 8)
assert ddj.pad_position(1, 3) == (15, 7)

ddj.OnInit()
assert calls["out"], "OnInit doit envoyer les états LED"

ddj.pads(0, False, 0x04, 100)
assert calls["notes"][-1] == (0, 36, 100)
ddj.pads(0, False, 0x04, 0)
assert calls["notes"][-1] == (0, 36, 0)

ddj.pads(0, False, 0x20, 100)
assert calls["grid"][(0, 0)] == 1
ddj.pads(0, False, 0x20, 100)
assert calls["grid"][(0, 0)] == 0

ddj.pads(1, False, 0x31, 100)
assert calls["selected"] == 5
ddj.pads(1, True, 0x32, 100)
assert 6 in calls["muted"]

ddj.potard(0, 0x13, 64)
assert calls["volume"][-1] == (1, 64 / 127.0, 2)
assert ddj.potard(6, 0x17, 64)
assert calls["filter"][-1] == (107, 33026, 1234)

event = types.SimpleNamespace(status=0x97, data1=0x00, data2=100, handled=False)
ddj.OnMidiMsg(event)
assert event.handled is True
assert calls["notes"][-1] == (5, 44, 100)

notes_before_button = list(calls["notes"])
button_event = types.SimpleNamespace(status=0x90, data1=0x70, data2=100, handled=False)
ddj.OnMidiMsg(button_event)
assert button_event.handled is True
assert calls["notes"] == notes_before_button

print("simulation: OK")
