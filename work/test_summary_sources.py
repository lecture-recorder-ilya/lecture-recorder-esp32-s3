from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs/recorder'))
from summary_sources import reconcile


class SourceTests(unittest.TestCase):
    def test_reassigned_audience_quote_is_not_still_homework(self):
        from ai_worker import validate_part
        quote='На дом решите задачу 15.'
        row=dict(id=7,start=1,end=4,text=quote,speaker_role='teacher')
        report=validate_part(dict(homework=[dict(quote=quote,segment_id=7,deadline='до пятницы')]),[row])
        report['segments']=[row]
        report=reconcile(report,fresh=True)
        self.assertEqual(len(report['homework']),1)
        for role in ('student','audience'):
            with self.subTest(role=role):
                report['segments'][0]['speaker_role']=role
                updated=reconcile(report)
                self.assertEqual(updated['homework'],[])
                item=updated['homework_review'][0]
                self.assertEqual(item['utterance_kind'],'audience')
                self.assertEqual(item['verification_status'],'needs_review')
                self.assertEqual((item['quote'],item['start'],item['end']),(quote,1,4))
                self.assertNotIn('deadline',item)
                self.assertEqual(reconcile(updated),updated)
                from transcript_quality import markdown
                exported=markdown(updated)
                self.assertNotIn('## Задания из записи',exported)
                self.assertIn('## Реплики без подтверждённой выдачи ДЗ',exported)
                self.assertIn(quote,exported)

    def test_newly_split_source_checks_roles_in_both_parts(self):
        report=dict(segments=[dict(id=20,start=5,end=6,text='На дом',speaker_role='teacher'),
                              dict(id=21,start=6,end=8,text='решите задачу 15.',speaker_role='audience')],
                    homework=[dict(quote='На дом решите задачу 15.',task='На дом решите задачу 15.',
                                   start=1,end=4,segment_id=7)])
        updated=reconcile(report)
        self.assertEqual(updated['homework'],[])
        item=updated['homework_review'][0]
        self.assertEqual((item['start'],item['end'],item['segment_id']),(5,8,20))
        self.assertEqual(item['original_source']['start'],1)

    def test_teacher_unknown_and_other_audience_do_not_remove_homework(self):
        quote='На дом решите задачу 15.'
        for role in ('teacher',None):
            report=dict(segments=[dict(id=7,start=1,end=4,text=quote,speaker_role=role),
                                  dict(id=8,start=2,end=3,text='Реплика.',speaker_role='audience')],
                        homework=[dict(quote=quote,task=quote,start=1,end=4,segment_id=7)])
            self.assertEqual(len(reconcile(report,fresh=True)['homework']),1)

    def test_deadline_correction_in_new_and_saved_reports(self):
        from ai_worker import validate_part
        from transcript_quality import markdown
        quote = 'На дом подготовьте отчёт. Сдайте до пятницы.'
        rows = [dict(id=1, start=2, end=5, text=quote)]
        proposal = dict(quote=quote, segment_id=1, deadline='до пятницы')
        old = validate_part(dict(homework=[proposal]), rows)
        for correction, latest in [
            ('Нет, давайте до понедельника.', 'до понедельника'),
            ('Нет, переносим на понедельник.', 'на понедельник'),
            ('Переносим срок на понедельник.', 'на понедельник'),
            ('Срок переносится с пятницы на понедельник.', 'на понедельник'),
        ]:
            with self.subTest(correction=correction):
                current = rows + [dict(id=2, start=5, end=8, text=correction)]
                stale = validate_part(dict(homework=[proposal]), current)['homework'][0]
                self.assertIsNone(stale['deadline'])
                new = validate_part(dict(homework=[dict(proposal, deadline=latest)]), current)
                checked = reconcile(dict(new, segments=current), fresh=True)
                self.assertEqual(checked['homework'][0]['deadline'], latest)
                self.assertEqual(checked['homework'][0]['end'], 8)
                saved = reconcile(dict(old, segments=current))
                self.assertFalse(saved['homework'])
                review = saved['homework_review'][0]
                self.assertNotIn('deadline', review)
                self.assertEqual(review['end'], 8)
                self.assertIn(correction, markdown(saved))
                self.assertEqual(reconcile(saved), saved)

    def test_saved_assignment_cancelled_or_unrelated_followup(self):
        quote = 'На дом подготовьте отчёт до пятницы.'
        task = dict(quote=quote, task=quote, deadline='до пятницы')
        rows = [dict(id=1, start=2, end=5, text=quote)]
        for text, start, active in [('Задание отменяется.', 5, False),
                                    ('Нет, проектор работает.', 5, True),
                                    ('Не отменяем задание.', 5, True),
                                    ('Нет, сдавать не надо.', 5, False),
                                    ('Задание отменяется.', 18, True)]:
            with self.subTest(text=text, start=start):
                current = rows + [dict(id=2, start=start, end=start+2, text=text)]
                saved = reconcile(dict(homework=[task], segments=current))
                self.assertEqual(bool(saved['homework']), active)
                if active:
                    self.assertEqual(saved['homework'][0]['deadline'], 'до пятницы')
                else:
                    self.assertNotIn('deadline', saved['homework_review'][0])

    def test_saved_summary_missing_a_correction_is_flagged_until_rebuilt(self):
        quote = 'Договорились отправить договор в пятницу.'
        report = dict(summary=[quote], segments=[dict(id=1, start=0, end=2, text=quote)])
        saved = reconcile(report)
        saved['segments'].append(dict(id=2, start=2, end=4, text='Нет, переносим на понедельник.'))
        checked = reconcile(saved)
        self.assertEqual(checked['summary_evidence'][0]['source_reason'], 'correction')
        self.assertNotIn('start', checked['summary_evidence'][0])
        self.assertEqual(reconcile(checked), checked)
        checked['segments'].pop()
        self.assertEqual(reconcile(checked)['summary'], [quote])

    def test_old_deadline_inside_corrected_quote_is_rechecked(self):
        quote = 'На дом подготовьте отчёт. Срок переносится с 15.11 на 20.11.'
        rows = [dict(id=1, start=2, end=5, text=quote)]
        for deadline, expected in [('15.11', None), ('20.11', '20.11')]:
            task = dict(quote=quote, task=quote, deadline=deadline)
            saved = reconcile(dict(homework=[task], segments=rows))
            self.assertEqual(saved['homework'][0]['deadline'], expected)

    def report(self):
        quote='Икс не равен пяти.'
        return dict(summary=[quote],summary_evidence=[dict(quote=quote,segment_id=7,start=1,end=4)],
                    segments=[dict(id=7,start=1,end=4,text=quote)])

    def test_shifted_segments_rebind_to_current_audio(self):
        old=reconcile(self.report(),fresh=True)
        old['segments']=[dict(id=30,start=12,end=16,text=old['summary'][0])]
        new=reconcile(old);anchor=new['summary_evidence'][0]
        self.assertEqual((anchor['segment_id'],anchor['start'],anchor['end']),(30,12,16))
        self.assertEqual(anchor['original_source']['start'],1)
        self.assertEqual(anchor['source_status'],'confirmed')

    def test_split_sentence_keeps_whole_quote(self):
        old=self.report();old['segments']=[dict(id=30,start=10,end=12,text='Икс не'),dict(id=31,start=12,end=15,text='равен пяти.')]
        anchor=reconcile(old)['summary_evidence'][0]
        self.assertEqual((anchor['segment_id'],anchor['start'],anchor['end']),(30,10,15))

    def test_ambiguous_or_missing_source_cannot_open_old_timestamp(self):
        for text in ['Икс не равен пяти.','Игрек равен пяти.']:
            old=self.report();old['segments']=[dict(id=i,start=10+i*5,end=14+i*5,text=text) for i in range(2)]
            new=reconcile(old);anchor=new['summary_evidence'][0]
            self.assertNotIn('start',anchor)
            self.assertEqual(anchor['original_source']['start'],1)
            self.assertIn('Источник нужно сверить',new['summary'][0])
            self.assertEqual(reconcile(new),new)

    def test_verified_repeated_quote_keeps_its_identity(self):
        report=self.report();report['segments'].append(dict(id=8,start=5,end=8,text=report['summary'][0]))
        stamped=reconcile(report,fresh=True)
        self.assertEqual(reconcile(stamped)['summary_evidence'][0]['start'],1)

    def test_reviewed_source_and_restoration_clear_pending_status(self):
        report=self.report();report['segments'][0]['needs_review']=True
        pending=reconcile(report)
        self.assertNotIn('start',pending['summary_evidence'][0])
        pending['segments'][0]['reviewed']=True
        restored=reconcile(pending)
        self.assertEqual(restored['summary'],report['summary'])
        self.assertEqual(restored['warnings'],[])

    def test_mac_read_applies_review_decision_before_binding(self):
        from transcript_quality import annotate,report_for
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'analysis').mkdir();(root/'study').mkdir()
            report=self.report();report['segments'][0]['needs_review']=True
            key=annotate(report)['segments'][0]['review_key']
            (root/'analysis/lecture-1.json').write_text(json.dumps(report))
            (root/'study/lecture-1.notes.json').write_text(json.dumps(dict(transcript_review={key:dict(reviewed=True)})))
            read=report_for(root,'lecture-1.wav')
            self.assertEqual(read['summary'],report['summary'])
            self.assertEqual(read['summary_evidence'][0]['source_status'],'confirmed')


if __name__=='__main__':unittest.main()
