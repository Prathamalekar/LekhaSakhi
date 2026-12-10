package in.onera.lekhasakhi.plugins;

import android.content.Intent;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Speaking on the phone (A6): Android's own TextToSpeech, in Hindi, with on-device voices only.
 * A line can carry her balance, so a voice that needs the network is never offered or used
 * (rule 6). One line at a time: a new line stops the last, which then resolves as stopped.
 */
@CapacitorPlugin(name = "Speech")
public class SpeechPlugin extends Plugin {
    private TextToSpeech tts;
    private volatile int status = 1;                         // 1 = starting, then SUCCESS or ERROR
    private final List<PluginCall> waiting = new ArrayList<>();
    private final Map<String, PluginCall> speaking = new ConcurrentHashMap<>();
    private final AtomicLong ids = new AtomicLong();

    @Override
    public void load() {
        tts = new TextToSpeech(getContext(), result -> {
            synchronized (waiting) {
                status = result;
                for (PluginCall call : waiting) answerVoices(call);
                waiting.clear();
            }
        });
        tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override public void onStart(String id) { }
            @Override public void onDone(String id) { finish(id, true); }
            @Override public void onStop(String id, boolean interrupted) { finish(id, false); }
            @Override @Deprecated public void onError(String id) { finish(id, false); }
            @Override public void onError(String id, int code) { finish(id, false); }
        });
    }

    private void finish(String id, boolean done) {
        PluginCall call = speaking.remove(id);
        if (call == null) return;
        JSObject out = new JSObject();
        out.put("spoken", done);
        call.resolve(out);
    }

    /** On-device Hindi voices that are installed. */
    public static boolean usable(Voice v) {
        return v != null && "hi".equals(v.getLocale().getLanguage()) && !v.isNetworkConnectionRequired()
            && !v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED);
    }

    private List<Voice> hindi() {
        List<Voice> out = new ArrayList<>();
        try {
            if (tts.getVoices() != null) for (Voice v : tts.getVoices()) if (usable(v)) out.add(v);
        } catch (RuntimeException e) {
            // Some engines throw here before their data is loaded: no voices yet.
        }
        return out;
    }

    private void answerVoices(PluginCall call) {
        JSObject out = new JSObject();
        JSArray list = new JSArray();
        if (status == TextToSpeech.SUCCESS) {
            for (Voice v : hindi()) {
                JSObject o = new JSObject();
                o.put("id", v.getName());
                o.put("lang", v.getLocale().toLanguageTag());
                o.put("quality", v.getQuality());
                list.put(o);
            }
            out.put("engine", tts.getDefaultEngine());
        }
        out.put("ready", status == TextToSpeech.SUCCESS);
        out.put("voices", list);
        call.resolve(out);
    }

    /** The engine's on-device Hindi voices (none: the app shows the line and chimes). */
    @PluginMethod
    public void voices(PluginCall call) {
        synchronized (waiting) {
            if (status == 1) waiting.add(call);
            else answerVoices(call);
        }
    }

    @PluginMethod
    public void speak(PluginCall call) {
        String text = call.getString("text");
        String voiceId = call.getString("voice");
        if (text == null || status != TextToSpeech.SUCCESS) {
            call.reject("not ready", "not_ready");
            return;
        }
        Voice chosen = null;
        for (Voice v : hindi()) if (v.getName().equals(voiceId)) chosen = v;
        if (chosen == null) {
            call.reject("no on-device Hindi voice", "no_voice");
            return;
        }
        tts.setVoice(chosen);
        tts.setSpeechRate(call.getFloat("rate", 0.9f));
        String id = "u" + ids.incrementAndGet();
        speaking.put(id, call);
        Bundle params = new Bundle();
        if (tts.speak(text, TextToSpeech.QUEUE_FLUSH, params, id) != TextToSpeech.SUCCESS) finish(id, false);
    }

    @PluginMethod
    public void stop(PluginCall call) {
        if (tts != null) tts.stop();
        for (String id : new ArrayList<>(speaking.keySet())) finish(id, false);
        call.resolve();
    }

    /** Opens the engine's screen to download its Hindi voice (it works offline after). */
    @PluginMethod
    public void installVoice(PluginCall call) {
        Intent intent = new Intent(TextToSpeech.Engine.ACTION_INSTALL_TTS_DATA);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            getContext().startActivity(intent);
            call.resolve();
        } catch (RuntimeException e) {
            call.reject("no installer", "no_installer");
        }
    }

    @Override
    protected void handleOnDestroy() {
        if (tts != null) tts.shutdown();
    }
}
