package ru.ilya.lecturerecorder;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

final class PhoneWordTimeline {
    private static final double MATCH_SECONDS = .08;
    private final PhonePhrases phrases;
    private final double overlap;
    private final List<JSONObject> pending = new ArrayList<>();

    PhoneWordTimeline(PhonePhrases phrases, double overlap) {
        this.phrases = phrases;
        this.overlap = overlap;
    }

    private static String lexical(JSONObject word) throws Exception {
        return word.getString("word").toLowerCase(Locale.ROOT).replace('ё', 'е')
                .replaceAll("^[«(]+|[.,;:!?…)»]+$", "");
    }

    private static boolean sameTime(JSONObject first, JSONObject second) throws Exception {
        boolean oneOriginal = first.optBoolean("_legacy_core") != second.optBoolean("_legacy_core");
        double tolerance = MATCH_SECONDS + (oneOriginal ? 1e-9 : -1e-9);
        return Math.abs(first.getDouble("end") - second.getDouble("end")) < tolerance
                && Math.max(first.getDouble("start"), second.getDouble("start"))
                < Math.min(first.getDouble("end"), second.getDouble("end"));
    }

    private static boolean gluedOverlap(JSONObject a, JSONObject b, String first, String second) throws Exception {
        if (!first.matches("[а-я]{3,}[.,!?;:]+[а-я]+") || !second.matches("[а-я]{3,}[.,!?;:]+[а-я]+")
                || !(first.startsWith(second) || second.startsWith(first))) return false;
        double intersection = Math.min(a.getDouble("end"), b.getDouble("end"))
                - Math.max(a.getDouble("start"), b.getDouble("start"));
        double span = Math.max(a.getDouble("end"), b.getDouble("end"))
                - Math.min(a.getDouble("start"), b.getDouble("start"));
        return span > 0 && intersection >= .8 * span;
    }

    void accept(JSONArray words, double boundary) throws Exception {
        int previous = pending.size();
        boolean[] matched = new boolean[previous];
        for (int i = 0; i < words.length(); i++) {
            JSONObject word = words.getJSONObject(i);
            String text = lexical(word);
            boolean possibleFragment = PhonePhrases.glued(text);
            int match = -1;
            double distance = Double.POSITIVE_INFINITY;
            for (int j = 0; j < previous; j++) {
                JSONObject other = pending.get(j);
                if (matched[j] || text.isEmpty()) continue;
                boolean close = sameTime(word, other);
                if (!close && !possibleFragment) continue;
                String prior = lexical(other);
                boolean glued = possibleFragment && gluedOverlap(word, other, text, prior);
                if (!close && !glued) continue;
                boolean same = text.equals(prior);
                if (!same && !glued && word.optBoolean("_legacy_core") == other.optBoolean("_legacy_core")) {
                    word.put("needs_review", true);
                    other.put("needs_review", true);
                    continue;
                }
                double delta = Math.abs(word.getDouble("end") - other.getDouble("end"));
                if (delta < distance) { distance = delta; match = j; }
            }
            if (match >= 0) {
                JSONObject other = pending.get(match);
                boolean same = text.equals(lexical(other));
                JSONObject keep = !other.optBoolean("_legacy_core") && word.optBoolean("_legacy_core") ? word : other;
                String prior = lexical(other);
                boolean mergeFragments = !same && possibleFragment && gluedOverlap(word, other, text, prior);
                if (mergeFragments) {
                    keep = text.length() > prior.length() ? word : other;
                    JSONObject alternative = keep == word ? other : word;
                    keep.put("alternative", new JSONObject().put("word", alternative.getString("word"))
                            .put("start", alternative.getDouble("start")).put("end", alternative.getDouble("end")));
                    keep.put("start", Math.min(word.getDouble("start"), other.getDouble("start")));
                    keep.put("end", Math.max(word.getDouble("end"), other.getDouble("end")));
                }
                if (!same || word.optBoolean("needs_review") || other.optBoolean("needs_review")) keep.put("needs_review", true);
                if (keep == word && !mergeFragments) {
                    pending.set(match, null);
                    pending.add(word);
                } else {
                    pending.set(match, keep);
                }
                matched[match] = true;
            } else {
                pending.add(word);
            }
        }
        pending.removeIf(word -> word == null);
        flush(boundary - overlap - MATCH_SECONDS);
    }

    void finish() throws Exception { flush(Double.POSITIVE_INFINITY); }

    private void flush(double before) throws Exception {
        JSONArray ready = new JSONArray();
        int count = 0;
        for (JSONObject word : pending) {
            if (word.getDouble("end") >= before) break;
            if (!word.optBoolean("_legacy_core")) word.put("needs_review", true);
            word.remove("_legacy_core");
            ready.put(word);
            count++;
        }
        pending.subList(0, count).clear();
        phrases.accept(ready);
    }
}
