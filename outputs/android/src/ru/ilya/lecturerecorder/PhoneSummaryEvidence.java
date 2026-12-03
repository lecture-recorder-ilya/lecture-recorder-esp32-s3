package ru.ilya.lecturerecorder;

import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

final class PhoneSummaryEvidence {
    private static final String LABEL = "(KEY|TASK)[ \\t]*:[ \\t]*";
    private static final String NUMBERS = "([0-9]{1,2}(?:(?:[ \\t]*,[ \\t]*|[ \\t]+)[0-9]{1,2})*)?";
    private static final Pattern SINGLE = Pattern.compile("(?i)[ \\t]*" + LABEL + "([0-9, ]{0,40})[ \\t]*");
    private static final Pattern PAIR = Pattern.compile("(?i)[ \\t]*" + LABEL + NUMBERS
            + "(?:[ \\t]*[,;|][ \\t]*|[ \\t]+)" + LABEL + NUMBERS + "[ \\t]*");
    private static final Pattern AFTER_CLASS = Pattern.compile(
            "на дом(?![\\p{L}])|домашнее задание|к следующ(?:ей|ему|им) (?:паре|занятию|уроку|семинару)",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern ASSIGNMENT = Pattern.compile(
            "(?<![\\p{L}])(?:реши(?:те)?|прочитай(?:те)?|подготовь(?:те)?|сделай(?:те)?|выполни(?:те)?|сдай(?:те)?|напиши(?:те)?|выучи(?:те)?|решить|прочитать|подготовить|сделать|выполнить|сдать|написать|выучить)(?![\\p{L}])",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern EXCLUDED_TASK = Pattern.compile(
            "[?]|например|допустим|в качестве примера|если бы|не\\s+(?:нужно|надо|реш|дел|сда|готов|буд)|(?:задани[ея] нет|задани[ея] не будет)",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern REPLACED_DEADLINE = Pattern.compile(
            "((?<![\\p{L}])(?:к|до)\\s+[\\p{L}0-9./:-]+(?:\\s+[\\p{L}0-9]+)?\\s+)не\\s+(?:надо|нужно)"
            + "(?=\\s*,\\s*(?:а\\s+)?(?:сдайте|сдать)\\s+(?:к|до)\\s+)",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern CONDITION_START = Pattern.compile("^(?:(?:если|когда),?|при условии,? что)\\s+",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern CONDITION_BODY = Pattern.compile("[,;:]\\s*\\S|\\sто\\s+",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern CONSEQUENCE = Pattern.compile("^то\\s+(?!(?:есть|же|самое|что)(?:\\s|$))",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern UNFINISHED = Pattern.compile(
            "(?<![\\p{L}])(?:не|ни|но|или|если|при|для|без|из|к|на|в|с|до|по|о|об|некой|такого|равен|равна|равно|плюс|минус)[ .,!?:;…]*$",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern CANCELLED = Pattern.compile(
            "(?:домашнее\\s+)?задани[ея]\\s+отмен(?:ено|яется|или|яем|яю)|(?<!не\\s)отмен(?:яю|яем|или)\\s+(?:задани[ея]|домашн[\\p{L}]*\\s+(?:работ|задани)[\\p{L}]*)|на дом\\s+(?:ничего\\s+)?не\\s+задаю",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern AGREEMENT = Pattern.compile(
            "(?<![\\p{L}])(?:договорились|решили|решено|согласовали|утвердили|срок)(?![\\p{L}])",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern CORRECTION = Pattern.compile(
            "^(?:нет(?:[,.:]|$|\\s+(?:перенос|не\\s|срок|сдайте|отмен))|(?:срок|дат[ау])\\s|перен(?:осим|если)\\s+(?:срок|на|с)\\s"
            + "|отмен(?:яем|яю|или)(?![\\p{L}])|(?:сдавать|делать|готовить)(?:\\s+[\\p{L}]+){0,3}\\s+не\\s+(?:надо|нужно))",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);

    static void add(String response, int first, int next, JSONArray segments, JSONArray summary,
                    JSONArray sources, JSONArray homework, Set<String> points, Set<String> tasks)
            throws JSONException {
        add(response,first,next,segments,summary,sources,homework,new JSONArray(),points,tasks);
    }

    static void add(String response, int first, int next, JSONArray segments, JSONArray summary,
                    JSONArray sources, JSONArray homework, JSONArray homeworkReview, Set<String> points, Set<String> tasks)
            throws JSONException {
        Set<Integer> keys = new TreeSet<>();
        Set<Integer> exercises = new TreeSet<>();
        for (String line : response.split("\\r\\n|[\\r\\n]")) {
            Matcher single = SINGLE.matcher(line);
            if (single.matches()) {
                addIndexes(single.group(1), single.group(2), first, next, keys, exercises);
                continue;
            }
            if (line.length() > 128) continue;
            Matcher pair = PAIR.matcher(line);
            if (!pair.matches() || pair.group(1).equalsIgnoreCase(pair.group(3))) continue;
            addIndexes(pair.group(1), pair.group(2), first, next, keys, exercises);
            addIndexes(pair.group(3), pair.group(4), first, next, keys, exercises);
        }
        for (int index : keys) {
            JSONObject evidence = point(segments, index);
            if (evidence == null) continue;
            String quote = evidence.getString("quote");
            if (quote.length() < 16 || !points.add(quote)) continue;
            summary.put(quote);
            sources.put(evidence);
        }
        for (int index : exercises) {
            JSONObject row = segments.getJSONObject(index);
            JSONObject evidence = withCorrections(segments, index, true);
            if (evidence == null) continue;
            String quote = evidence.getString("quote");
            String taskContext = REPLACED_DEADLINE.matcher(quote).replaceAll("$1");
            if (CANCELLED.matcher(quote).find()) continue;
            String kind=HomeworkEvidence.kind(quote,row);
            if(!kind.equals("assignment")) {
                homeworkReview.put(evidence.put("verification_status","needs_review")
                        .put("utterance_kind",kind).put("review_note",HomeworkEvidence.note(kind)));
                continue;
            }
            if (EXCLUDED_TASK.matcher(taskContext).find()
                    || !tasks.add(quote)) continue;
            homework.put(evidence.put("task", quote));
        }
    }

    private static void addIndexes(String role, String numbers, int first, int next, Set<Integer> keys, Set<Integer> exercises) {
        if (numbers == null) return;
        Set<Integer> selected = role.equalsIgnoreCase("KEY") ? keys : exercises;
        for (String number : numbers.trim().split("[, \\t]+")) {
            if (!number.matches("[0-9]{1,2}")) continue;
            int index = first + Integer.parseInt(number) - 1;
            if (index >= first && index < next && selected.size() < 4) selected.add(index);
        }
    }

    private static JSONObject point(JSONArray segments, int index) throws JSONException {
        JSONObject row = segments.getJSONObject(index);
        if (row.optBoolean("needs_review")) return null;
        String quote = row.getString("text").trim();
        if (UNFINISHED.matcher(quote).find() && !openCondition(quote)) return null;
        int previous = index - 1;
        if (CONSEQUENCE.matcher(quote).find()) {
            return previous >= 0 ? conditional(segments, previous, index) : null;
        }
        if (openCondition(quote)) {
            return index + 1 < segments.length() ? conditional(segments, index, index + 1) : null;
        }
        if (AGREEMENT.matcher(quote).find()) return withCorrections(segments, index, false);
        return anchor(row, index, quote);
    }

    private static JSONObject withCorrections(JSONArray segments, int index, boolean homework) throws JSONException {
        JSONObject row = segments.getJSONObject(index);
        if (row.optBoolean("needs_review")) return null;
        String quote = row.getString("text").trim();
        double end = row.getDouble("end");
        for (int i = index + 1; i < Math.min(segments.length(), index + 3); i++) {
            JSONObject following = segments.getJSONObject(i);
            double gap = following.getDouble("start") - end;
            String text = following.getString("text").trim();
            if (gap < -.25 || gap > 2) break;
            if (!CORRECTION.matcher(text).find() && !CANCELLED.matcher(text).lookingAt()) break;
            String role = following.optString("speaker_role");
            if (homework && ("student".equals(role) || "audience".equals(role))) break;
            if (following.optBoolean("needs_review")) return null;
            quote += " " + text;
            end = following.getDouble("end");
        }
        return anchor(row, index, quote).put("end", end);
    }

    private static JSONObject conditional(JSONArray segments, int first, int next) throws JSONException {
        JSONObject condition = segments.getJSONObject(first);
        JSONObject result = segments.getJSONObject(next);
        if (condition.optBoolean("needs_review") || result.optBoolean("needs_review")) return null;
        String left = condition.getString("text").trim();
        String right = result.getString("text").trim();
        double gap = result.getDouble("start") - condition.getDouble("end");
        if (!openCondition(left) || !CONSEQUENCE.matcher(right).find() || UNFINISHED.matcher(right).find()
                || gap < -.25 || gap > 1.5) {
            return null;
        }
        return anchor(condition, first, left + " " + right).put("end", result.getDouble("end"));
    }

    private static boolean openCondition(String text) {
        Matcher start = CONDITION_START.matcher(text);
        return start.find() && !text.endsWith("?")
                && (text.matches("(?s).*[,;:…]$") || text.endsWith("...")
                    || !CONDITION_BODY.matcher(text.substring(start.end())).find());
    }

    private static JSONObject anchor(JSONObject row, int index, String quote) throws JSONException {
        return new JSONObject().put("quote", quote).put("segment_id", index)
                .put("start", row.getDouble("start")).put("end", row.getDouble("end"));
    }

    private PhoneSummaryEvidence() {}
}
