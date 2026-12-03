import re

AFTER=re.compile(r'домашн\w*\s+(?:задани|работ)|на дом\b|(?:на|к) следующ|после (?:пары|занятия|урока)')
ACTION=re.compile(r'\b(?:подготовьте|прочитайте|решите|выучите|изучите|сдайте|напишите|повторите|сделайте|выполните)\b|(?:нужно|надо|следует)\s+(?:будет\s+)?(?:решить|прочитать|подготовить|написать|сдать|выучить|сделать|выполнить)\b')
LABEL=re.compile(r'(?:^|[.!]\s+)(?:ваше\s+)?домашн\w*\s+(?:задани\w*|работ\w*)\s*[:—-]\s*(?:задач|пример|глав|параграф|упражнен)')
EXAMPLE=re.compile(r'например|допустим|в качестве примера|для примера|представьте|если бы|пример\s+(?:домашн|задани)')
CLARIFY=re.compile(r'я\s+(?:(?:правильно|верно)\s+)?понял|правильно\s+(?:я\s+)?понимаю|вы\s+(?:сказали|задали)|то есть\s+(?:нам|на дом)')
PERSONAL=re.compile(r'\b(?:мне|нам)\s+(?:надо|нужно)|\bя\s+(?:должен|должна)|в аудитории|(?:сосед|одногруппник|студент|кто-то|он|она)\b.{0,35}\b(?:сказал\w*|говорит|надо)')
LABELS={'question':'Это вопрос, выдача ДЗ не подтверждена.','example':'Это учебный пример, выдача ДЗ не подтверждена.',
        'clarification':'Это переспрос, выдачу ДЗ нужно сверить.','audience':'Это личная или чужая реплика, выдачу ДЗ нужно сверить.',
        'classwork':'Самостоятельная работа после занятия не подтверждена.','unsupported':'Формулировку ДЗ нужно сверить.'}


def classify(quote,roles=()):
    text=re.sub(r'\s+',' ',quote).strip().lower()
    if '?' in text:return 'question'
    if EXAMPLE.search(text):return 'example'
    if CLARIFY.search(text):return 'clarification'
    if PERSONAL.search(text) or any(role in ('student','audience') for role in roles):return 'audience'
    if not AFTER.search(text):return 'classwork'
    if not ACTION.search(text) and not LABEL.search(text):return 'unsupported'
    return 'assignment'


UNSET_DEADLINE = re.compile(
    r'\b(?:срок|дат[ау])\s+(?:(?:ещ[её]|пока)\s+)*(?:'
    r'не\s+(?:утвержд[её]н\w*|определ[её]н\w*|извест\w*|назнач\w*)|'
    r'(?:уточним|сообщу|назову)\s+(?:позже|потом))\b')
TENTATIVE_WORD = r'(?:возможно|вероятно|ориентировочно|примерно|приблизительно|около|предварительно)'
TENTATIVE_DEADLINE_PREFIX = re.compile(
    r'\b(?:не|' + TENTATIVE_WORD + r')[,\s]+(?:(?:к|до|в|на)\s+)?$')
TENTATIVE_DEADLINE_SUFFIX = re.compile(
    r'^\s*,?\s*(?:(?:это\s+)?(?:пока\s+)?' + TENTATIVE_WORD + r'\b|не\s+(?:надо|нужно)\b)')
TENTATIVE_DEADLINE = re.compile(r'\b' + TENTATIVE_WORD + r'\b|^не\s+(?:к|до|в|на)\b')
CANCELLED_HOMEWORK = re.compile(
    r'(?<!не )\b(?:задани[ея]\s+отмен(?:ено|яется|или|яем|яю)|'
    r'отмен(?:яю|яем|или)\s+(?:задани[ея]|домашн\w*\s+(?:работ|задани)\w*)|'
    r'на дом\s+(?:ничего\s+)?не\s+задаю)\b')
DEADLINE_CHANGE = re.compile(
    r'(?<!не )\b(?:срок\s+(?:переносится|переносим|перенес[её]н|теперь)|'
    r'переносим\s+срок|перен(?:осим|если)(?=\s+(?:на|с)\s))\b'
    r'(?:\s+с\s+[^!?;]{1,50}?(?=\s+на\s))?'
    r'|\bнет[,\s:—-]+(?:давайте\s+)?(?:сдайте\s+)?(?=(?:до|к|на|в)\s)')
CORRECTION_START = re.compile(r'^(?:(?:срок|дат[ау])\s|(?:сдавать|делать|готовить)\s+не\s+(?:надо|нужно)\b)')


def normalized(text):
    return ' '.join(text.casefold().split())


def following_corrections(rows, last):
    end = rows[last]['end']
    for row in rows[last+1:last+3]:
        text = normalized(row['text'])
        if not -.25 <= row['start'] - end <= 2:
            break
        correction = re.sub(r'^нет[,\s:—-]+', '', text)
        if not (CORRECTION_START.match(correction) or DEADLINE_CHANGE.match(text)
                or DEADLINE_CHANGE.match(correction) or CANCELLED_HOMEWORK.match(correction)):
            break
        yield row
        end = row['end']


def grounded_deadline(value, quote):
    quote = normalized(quote)
    if not isinstance(value, str) or not value.strip() or UNSET_DEADLINE.search(quote):
        return None
    phrase = normalized(value)
    if TENTATIVE_DEADLINE.search(phrase):
        return None
    pattern = r'(?<!\w)(?<!\d[.,:/-])' + re.escape(phrase) + r'(?!\w|[.,:/-]\d)'
    changed = max((m.end() for m in DEADLINE_CHANGE.finditer(quote)), default=0)
    for match in re.finditer(pattern, quote):
        if (match.start() >= changed and not TENTATIVE_DEADLINE_PREFIX.search(quote[:match.start()])
                and not TENTATIVE_DEADLINE_SUFFIX.search(quote[match.end():])):
            return value.strip()
    return None
