package in.onera.lekhasakhi.plugins;

import java.util.ArrayList;
import java.util.List;
import java.util.TreeMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The scanner's half of offline/qrFrames.ts: it keeps the frames of one payload
 * (LS1:n/total:crc:data) until it has them all. Joining them and checking the CRC is the web
 * code's job; here a frame of another payload starts over, and anything else is ignored.
 */
public final class QrFrames {
    private static final Pattern FRAME = Pattern.compile("^LS1:(\\d{1,2})/(\\d{1,2}):([0-9a-f]{8}):[A-Za-z0-9_-]*$");

    private final TreeMap<Integer, String> frames = new TreeMap<>();
    private String crc = "";
    private int total = 0;

    /** True when the text was a new frame of ours. */
    public synchronized boolean add(String text) {
        if (text == null) return false;
        Matcher m = FRAME.matcher(text.trim());
        if (!m.matches()) return false;
        int index = Integer.parseInt(m.group(1));
        int count = Integer.parseInt(m.group(2));
        if (index < 1 || count < 1 || index > count) return false;
        if (!m.group(3).equals(crc)) {
            frames.clear();
            crc = m.group(3);
            total = count;
        }
        if (count != total || frames.containsKey(index)) return false;
        frames.put(index, text.trim());
        return true;
    }

    public synchronized int have() { return frames.size(); }
    public synchronized int need() { return total; }
    public synchronized boolean complete() { return total > 0 && frames.size() == total; }

    /** The frames, in order. */
    public synchronized List<String> all() { return new ArrayList<>(frames.values()); }
}
