import shutil
from pathlib import Path

import numpy as np
import pytest

from kessio_audio import synth
from kessio_audio.annotate import annotate_rules, segment, join, _numbered
from kessio_audio.manuscript import split_chapters
from kessio_audio.script import Bed, Pause, ParagraphBreak, Sfx, Speech, parse, strip_tags
from kessio_audio.sounds import SoundLibrary

EXEMPLE = Path(__file__).parent.parent / "exemple" / "roman_exemple.txt"


def test_split_chapters():
    chs = split_chapters(EXEMPLE.read_text(encoding="utf-8"))
    assert [c.title for c in chs] == ["Chapitre 1 — L'auberge du Corbeau", "Chapitre 2 — Le duel"]


def test_parse_tags_and_dialogue():
    s = parse("# Titre\n\nIl entra. [bruit: porte, vol=50%] [ambiance: pluie]\n\n"
              "[voix: Mirna] — Viens ici !\n\nElle dit « non » puis partit. [pause: 2] [/ambiance]")
    kinds = [type(e).__name__ for e in s.events]
    assert s.title == "Titre"
    sfx = next(e for e in s.events if isinstance(e, Sfx))
    assert sfx.name == "porte" and sfx.volume == 0.5
    beds = [e for e in s.events if isinstance(e, Bed)]
    assert beds[0].name == "pluie" and beds[1].name is None
    speech = [e for e in s.events if isinstance(e, Speech)]
    assert ("Viens ici !", "Mirna") in [(e.text, e.voice) for e in speech]
    assert ("non", "dialogue") in [(e.text, e.voice) for e in speech]
    assert any(isinstance(e, Pause) and e.seconds == 2 for e in s.events)
    assert "ParagraphBreak" in kinds


def test_voice_resets_each_paragraph():
    s = parse("[voix: Kragnar] — Debout !\n\n— Jamais.")
    voices = [e.voice for e in s.events if isinstance(e, Speech)]
    assert voices == ["Kragnar", "dialogue"]


def test_annotation_preserves_text():
    text = EXEMPLE.read_text(encoding="utf-8")
    out, notes = annotate_rules(text)
    assert notes
    assert " ".join(strip_tags(out).split()) == " ".join(text.split())


def test_dialogue_does_not_trigger_rules():
    out, notes = annotate_rules("— Range ton épée, les lames s'entrechoquent trop souvent ici.")
    assert not notes


def test_claude_insertion_by_sentence_id():
    paras = segment("Il leva son épée. Le choc fut terrible.\n\n— Assez !")
    _, index = _numbered(paras)
    pi, si = index["P1.S2"]
    paras[pi].after.setdefault(si, []).append("[bruit: epee]")
    pi, si = index["P2.S1"]
    paras[pi].before.setdefault(si, []).append("[voix: Sera]")
    assert join(paras) == "Il leva son épée. Le choc fut terrible. [bruit: epee]\n\n[voix: Sera] — Assez !\n"


@pytest.mark.parametrize("name", list(synth.SFX) + list(synth.AMBIANCES))
def test_synth_sounds_valid(name):
    x = SoundLibrary().get(name)
    assert x is not None and np.all(np.isfinite(x)) and np.max(np.abs(x)) > 0.1


def test_aliases_and_user_files(tmp_path):
    lib = SoundLibrary(tmp_path)
    assert lib.resolve_name("Orage") == "tonnerre"
    assert lib.resolve_name("épée") is None or lib.resolve_name("épée") == "epee"
    assert lib.resolve_name("dragon") is None
    from kessio_audio.audio import save_wav
    save_wav(tmp_path / "dragon_1.wav", np.ones(4410, dtype=np.float32) * 0.5)
    assert lib.resolve_name("dragon") == "dragon"
    assert len(lib.get("dragon")) == 4410


@pytest.mark.skipif(not (shutil.which("espeak-ng") and shutil.which("ffmpeg")), reason="espeak-ng/ffmpeg absents")
def test_full_render(tmp_path):
    from kessio_audio.project import Project
    from kessio_audio.render import Producer, build_m4b
    p = Project.create(tmp_path / "p", EXEMPLE)
    p.config["moteur_tts"] = "espeak"
    for ch in p.chapters():
        new, _ = annotate_rules(ch.text)
        ch.path.write_text(new, encoding="utf-8")
    prod = Producer(p)
    for ch in p.chapters():
        out, res = prod.render_chapter(ch)
        assert out.exists() and res.duration > 5 and not res.warnings
        assert np.all(np.isfinite(res.audio))
    assert build_m4b(p).stat().st_size > 10000


def test_annotate_claude_with_mock(monkeypatch):
    import json
    import sys
    import types
    from kessio_audio.annotate import annotate_claude

    reply = {"personnages": [{"nom": "Sera", "description": "femme, voix grave"}],
             "indications": [
                 {"phrase": "P1.S2", "position": "apres", "balise": "bruit", "valeur": "epee",
                  "volume": 0.8, "mode": None, "raison": "choc"},
                 {"phrase": "P2.S1", "position": "avant", "balise": "voix", "valeur": "Sera",
                  "volume": None, "mode": None, "raison": "locutrice"},
                 {"phrase": "P1.S1", "position": "avant", "balise": "ambiance", "valeur": "licorne",
                  "volume": None, "mode": None, "raison": "son inexistant"}]}

    class Stream:
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def get_final_message(self):
            block = types.SimpleNamespace(type="text", text=json.dumps(reply))
            return types.SimpleNamespace(stop_reason="end_turn", content=[block])

    captured = {}
    class Client:
        def __init__(self):
            self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(stream=self._stream))
        def _stream(self, **kw):
            captured.update(kw)
            return Stream()

    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=Client))
    out, notes, persos = annotate_claude("Il leva son épée. Le choc fut terrible.\n\n— Assez !", SoundLibrary())
    assert out == "Il leva son épée. Le choc fut terrible. [bruit: epee, vol=0.80]\n\n[voix: Sera] — Assez !\n"
    assert persos[0]["nom"] == "Sera"
    assert any("licorne" in n for n in notes)
    assert captured["model"] == "claude-opus-5-5"
    assert captured["output_config"]["format"]["type"] == "json_schema"
