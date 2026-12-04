import argparse,json,os,wave
from transcript_cache import identity,prepare,checkpoint
from asr_windows import audio_window,boundary_at_pause
from asr_segments import phrase_rows,restore_word_onsets
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parent.parent

def save(path,data):
 temp=path.with_suffix(path.suffix+'.tmp')
 temp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')), encoding='utf-8')
 temp.replace(path)

class CharacterWeightsChanged(Exception):
 pass


def run(audio_path,result_path,progress_path):
 try:
  _run(audio_path,result_path,progress_path,allow_fast_character=True)
 except CharacterWeightsChanged:
  _run(audio_path,result_path,progress_path,allow_fast_character=False)


def _run(audio_path,result_path,progress_path,allow_fast_character):
 import numpy as np
 from speech_gate import speech_profile
 from speech_quality import usable,clean_asr_text
 from quality_asr import Decoder
 from power_budget import Budget
 from speech_context import context_for_recording
 budget=Budget();decoder=Decoder(allow_fast_character=allow_fast_character)
 done=dict(status='processing',stage='transcribed',percent=60,transcript_engine=decoder.engine,message='GigaAM: речь распознана, готовлю конспект')
 cache=result_path.with_suffix('.transcript.json')
 try:
  with wave.open(str(audio_path)) as audio:
   rate=audio.getframerate();total=audio.getnframes();duration=total/rate
   if rate!=16000 or audio.getsampwidth()!=2 or audio.getnchannels()!=1:raise ValueError('Ожидается PCM16 mono 16 кГц.')
   step=20*rate
   expected=identity(audio_path,decoder.engine)
   old=prepare(cache,expected,total,step)
   recovered=restore_word_onsets(old['segments'])
   if recovered!=old['segments']:
    old=dict(old,segments=recovered)
    save(cache,old)
   if old['complete']:
    save(progress_path,done);return
   segments=old['segments']
   for offset in range(old.get('completed_frames',0),total,step):
    save(progress_path,dict(status='processing',stage='transcribing',percent=5+round(55*offset/max(1,total)),message=f'GigaAM: распознаю {offset//rate//60} из {int(duration)//60+1} мин'))
    read_start,read_end=audio_window(offset,step,total,rate)
    audio.setpos(read_start);samples=np.frombuffer(audio.readframes(read_end-read_start),dtype='<i2').astype(np.float32)/32768
    emit_start=boundary_at_pause(samples,offset-read_start,rate)/rate
    emit_end=boundary_at_pause(samples,min(total,offset+step)-read_start,rate)/rate
    profile=speech_profile(samples)
    ranges=profile.padded or profile.quiet
    if ranges:
     first,last=ranges[0][0],ranges[-1][1]
     context=context_for_recording(audio_path.name,offset/rate)
     terms=(context['prompt'] or '').split(', ') if context['prompt'] else []
     text=clean_asr_text(decoder.transcribe(samples,terms,speech=profile,emit_start=emit_start,emit_end=emit_end))
     if decoder.engine!=expected['engine']:raise CharacterWeightsChanged()
     rows=phrase_rows(text,decoder.last,read_start/rate,
                                 read_start/rate+max(emit_start,first),
                                 min(duration,read_start/rate+min(emit_end,last)),len(segments))
     segments.extend(restore_word_onsets(rows,segments[-1]['start'] if segments else 0))
    if offset + step < total:
     save(cache,checkpoint(expected,segments,duration,offset+step))
     budget.checkpoint(force=True)
  save(cache,checkpoint(expected,segments,duration,total,complete=True))
  save(progress_path,done)
 finally:decoder.close()

if __name__=='__main__':
 import importlib.util,sys
 if importlib.util.find_spec('torch') is None:
  os.execv(str(PROJECT/'work/ai-env/bin/python'),[str(PROJECT/'work/ai-env/bin/python'),str(Path(__file__)),*sys.argv[1:]])
 os.nice(10)
 p=argparse.ArgumentParser();p.add_argument('audio');p.add_argument('result');p.add_argument('progress');a=p.parse_args()
 try:run(Path(a.audio),Path(a.result),Path(a.progress))
 except Exception as exc:
  save(Path(a.progress),dict(status='error',stage='error',percent=0,message=str(exc)[:1000]));raise
