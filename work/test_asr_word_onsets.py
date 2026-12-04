import copy
import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'outputs/recorder'))
from asr_segments import restore_word_onsets
from quality_asr import Decoder, ENGINE
from transcript_cache import checkpoint, identity, valid
import qwen_transcribe


def clipped():
    return dict(id=7, start=20.0, end=20.7, text='Слова.', timing='asr_words', needs_review=True,
                words=[dict(word='Слова.', start=20.0, end=20.24, confidence=.91)],
                recognition=dict(audio_offset=18.0, word_evidence=[
                    dict(text='Слова.', start=1.92, end=2.24, confidence=.91)]))


class WordOnsetTests(unittest.TestCase):
    def test_restores_only_proven_clipped_word_and_preserves_input(self):
        before = clipped()
        original = copy.deepcopy(before)
        after = restore_word_onsets([before])[0]
        self.assertEqual(after['start'], 19.92)
        self.assertEqual(after['words'][0]['start'], 19.92)
        self.assertEqual(after['timing_start_original'], 20)
        for field in ('id', 'text', 'end', 'needs_review', 'recognition'):
            self.assertEqual(after[field], before[field])
        self.assertEqual(before, original)
        self.assertEqual(restore_word_onsets([after]), [after])

    def test_does_not_move_to_a_different_word_or_before_prior_row(self):
        row = clipped()
        row['words'][0]['word'] = 'другое'
        self.assertEqual(restore_word_onsets([row]), [row])
        row = clipped()
        self.assertEqual(restore_word_onsets([row], 19.95)[0]['start'], 19.95)
        self.assertEqual(restore_word_onsets([row], 20), [row])

    def test_does_not_move_across_a_pause_or_with_stale_edited_text(self):
        for end in (1.7, 2.0):
            row = clipped()
            row['recognition']['word_evidence'][0]['end'] = end
            self.assertEqual(restore_word_onsets([row]), [row])
        row = clipped()
        row['text'] = 'Исправлено человеком.'
        self.assertEqual(restore_word_onsets([row]), [row])

    def test_ignores_missing_or_malformed_legacy_evidence(self):
        for changes in ({'recognition': None}, {'recognition': 'legacy'}, {'words': []},
                        {'timing': 'audio_excerpt'}, {'recognition': {'audio_offset': True}},
                        {'recognition': {'audio_offset': float('nan')}},
                        {'recognition': {'audio_offset': 18, 'word_evidence': ['bad']}}):
            row = dict(clipped(), **changes)
            self.assertEqual(restore_word_onsets([row]), [row])
        for value in (float('nan'), float('inf'), True, '1.92'):
            row = clipped()
            row['recognition']['word_evidence'][0]['start'] = value
            self.assertEqual(restore_word_onsets([row]), [row])

    def test_start_of_file_and_already_complete_word_are_unchanged(self):
        for start in (19.92, 0):
            row = clipped()
            row['start'] = row['words'][0]['start'] = start
            self.assertEqual(restore_word_onsets([row]), [row])

    def test_completed_cache_is_repaired_by_worker_without_model_inference(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            audio = root/'input.wav'
            with wave.open(str(audio), 'wb') as stream:
                stream.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                stream.writeframes(bytes(21*32000))
            cache = root/'result.transcript.json'
            expected = identity(audio, ENGINE)
            cache.write_text(json.dumps(checkpoint(expected, [clipped()], 21, 21*16000, True)))
            with patch.object(Decoder, 'transcribe', side_effect=AssertionError('unexpected inference')):
                qwen_transcribe.run(audio, root/'result.json', root/'progress.json')
            result = json.loads(cache.read_text())
            self.assertTrue(valid(result, expected, 21*16000, 20*16000))
            self.assertTrue(result['complete'])
            self.assertEqual(result['segments'][0]['start'], 19.92)
            self.assertEqual(result['identity'], expected)


if __name__ == '__main__':
    unittest.main()
