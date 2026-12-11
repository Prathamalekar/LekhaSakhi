package in.onera.lekhasakhi.plugins;

import android.Manifest;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.util.ArrayList;

/**
 * Listening on the phone (the prototype's A6, docs/PROTOTYPE_PLAN.md): Android's own speech
 * recognizer in Hindi, asked to prefer the on-device model, so a turn is heard with no internet
 * once the phone's offline Hindi pack is installed. With no pack the on-device recognizer refuses
 * (error 12 or 13), so it is asked once more without preferring it, and the phone's online
 * service listens when there is internet. What it hears is never final: the app reads it back
 * and it counts only after her "haan".
 *
 * One utterance at a time. listen() resolves once, with up to five alternatives, or with an
 * error name ("silence" when nothing was said). finish() asks for the result now; stop() drops it.
 * The words heard so far come as "partial" events, for the screen only.
 */
@CapacitorPlugin(
    name = "Listen",
    permissions = { @Permission(strings = { Manifest.permission.RECORD_AUDIO }, alias = "microphone") }
)
public class ListenPlugin extends Plugin {
    private static final String LANGUAGE = "hi-IN";
    private final Handler main = new Handler(Looper.getMainLooper());
    private SpeechRecognizer recognizer;
    private PluginCall current;

    /** Whether the phone can listen at all, and whether it has an on-device recognizer. */
    @PluginMethod
    public void available(PluginCall call) {
        JSObject out = new JSObject();
        out.put("available", SpeechRecognizer.isRecognitionAvailable(getContext()));
        out.put("onDevice", Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(getContext()));
        out.put("microphone", getPermissionState("microphone") == PermissionState.GRANTED);
        call.resolve(out);
    }

    @PluginMethod
    public void listen(PluginCall call) {
        if (getPermissionState("microphone") != PermissionState.GRANTED) {
            requestPermissionForAlias("microphone", call, "afterMicrophone");
            return;
        }
        main.post(() -> start(call, call.getBoolean("preferOffline", true)));
    }

    @PermissionCallback
    private void afterMicrophone(PluginCall call) {
        if (getPermissionState("microphone") == PermissionState.GRANTED) main.post(() -> start(call, call.getBoolean("preferOffline", true)));
        else answer(call, new ArrayList<>(), null, "not-allowed");
    }

    /** Ask for the result now: the recognizer stops listening and sends what it heard. */
    @PluginMethod
    public void finish(PluginCall call) {
        main.post(() -> {
            if (recognizer != null) recognizer.stopListening();
            call.resolve();
        });
    }

    /** Stop and drop: the waiting listen() resolves as "aborted". */
    @PluginMethod
    public void stop(PluginCall call) {
        main.post(() -> {
            PluginCall waiting = current;
            release();
            if (waiting != null) answer(waiting, new ArrayList<>(), null, "aborted");
            call.resolve();
        });
    }

    private void start(PluginCall call, boolean preferOffline) {
        PluginCall before = current;
        release();
        if (before != null && before != call) answer(before, new ArrayList<>(), null, "aborted");
        if (!SpeechRecognizer.isRecognitionAvailable(getContext())) {
            answer(call, new ArrayList<>(), null, "not-supported");
            return;
        }
        current = call;
        recognizer = SpeechRecognizer.createSpeechRecognizer(getContext());
        recognizer.setRecognitionListener(new Heard(call, preferOffline));
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, LANGUAGE);
        intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5);
        intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        intent.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, preferOffline);
        intent.putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, getContext().getPackageName());
        recognizer.startListening(intent);
    }

    private void release() {
        if (recognizer != null) {
            recognizer.cancel();
            recognizer.destroy();
            recognizer = null;
        }
        current = null;
    }

    private void answer(PluginCall call, ArrayList<String> texts, float[] scores, String error) {
        JSObject out = new JSObject();
        JSArray alternatives = new JSArray();
        for (int i = 0; i < texts.size(); i++) {
            JSObject a = new JSObject();
            a.put("text", texts.get(i));
            a.put("confidence", scores != null && i < scores.length && scores[i] >= 0 ? scores[i] : 0);
            alternatives.put(a);
        }
        out.put("alternatives", alternatives);
        if (error != null) out.put("error", error);
        call.resolve(out);
    }

    /** Android's error codes, as the app's names: silence is not an error. */
    public static String errorName(int code) {
        switch (code) {
            case SpeechRecognizer.ERROR_NO_MATCH:
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                return "silence";
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_NETWORK_TIMEOUT:
            case SpeechRecognizer.ERROR_SERVER:
                return "network";
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                return "not-allowed";
            case SpeechRecognizer.ERROR_CLIENT:
                return "aborted";
            case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                return "busy";
            case 12:   // ERROR_LANGUAGE_NOT_SUPPORTED (API 31)
            case 13:   // ERROR_LANGUAGE_UNAVAILABLE (API 31): no Hindi pack and no network
                return "language-unavailable";
            default:
                return "error-" + code;
        }
    }

    /** The on-device recognizer has no Hindi pack (or no Hindi): worth asking the online one. */
    public static boolean noOfflinePack(int code) {
        return code == 12 || code == 13;
    }

    private final class Heard implements RecognitionListener {
        private final PluginCall call;
        private final boolean preferOffline;

        Heard(PluginCall call, boolean preferOffline) {
            this.call = call;
            this.preferOffline = preferOffline;
        }

        private boolean mine() { return current == call; }

        @Override public void onReadyForSpeech(Bundle params) { }
        @Override public void onBeginningOfSpeech() { }
        @Override public void onRmsChanged(float rmsdB) { }
        @Override public void onBufferReceived(byte[] buffer) { }
        @Override public void onEndOfSpeech() { }
        @Override public void onEvent(int eventType, Bundle params) { }

        @Override
        public void onPartialResults(Bundle partial) {
            if (!mine()) return;
            ArrayList<String> texts = partial.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            if (texts == null || texts.isEmpty()) return;
            JSObject event = new JSObject();
            event.put("text", texts.get(0));
            notifyListeners("partial", event);
        }

        @Override
        public void onResults(Bundle results) {
            if (!mine()) return;
            ArrayList<String> texts = results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            float[] scores = results.getFloatArray(SpeechRecognizer.CONFIDENCE_SCORES);
            release();
            if (texts == null || texts.isEmpty()) answer(call, new ArrayList<>(), null, "silence");
            else answer(call, texts, scores, null);
        }

        @Override
        public void onError(int error) {
            if (!mine()) return;
            if (preferOffline && noOfflinePack(error)) {
                start(call, false);       // no offline Hindi pack: once more, online
                return;
            }
            release();
            answer(call, new ArrayList<>(), null, errorName(error));
        }
    }

    @Override
    protected void handleOnDestroy() {
        main.post(this::release);
    }
}
