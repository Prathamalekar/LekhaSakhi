package in.onera.lekhasakhi.plugins;

import android.Manifest;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.ModelDownloadListener;
import android.speech.RecognitionListener;
import android.speech.RecognitionSupport;
import android.speech.RecognitionSupportCallback;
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
import java.util.List;
import java.util.concurrent.Executor;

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

    private Intent hindi() {
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, LANGUAGE);
        return intent;
    }

    private static boolean has(List<String> tags) {
        for (String tag : tags) if (tag.equalsIgnoreCase(LANGUAGE) || tag.equalsIgnoreCase("hi")) return true;
        return false;
    }

    /**
     * The phone's offline Hindi pack for listening: "installed", "pending" (downloading),
     * "available" (can be downloaded), "unsupported" (the on-device recognizer has no Hindi) or
     * "unknown" (Android before 13, or no on-device recognizer).
     */
    @PluginMethod
    public void offlinePack(PluginCall call) {
        if (Build.VERSION.SDK_INT < 33 || !SpeechRecognizer.isOnDeviceRecognitionAvailable(getContext())) {
            JSObject out = new JSObject();
            out.put("state", "unknown");
            call.resolve(out);
            return;
        }
        main.post(() -> {
            SpeechRecognizer onDevice = SpeechRecognizer.createOnDeviceSpeechRecognizer(getContext());
            Executor now = Runnable::run;
            onDevice.checkRecognitionSupport(hindi(), now, new RecognitionSupportCallback() {
                @Override
                public void onSupportResult(RecognitionSupport support) {
                    String state = has(support.getInstalledOnDeviceLanguages()) ? "installed"
                        : has(support.getPendingOnDeviceLanguages()) ? "pending"
                        : has(support.getSupportedOnDeviceLanguages()) ? "available" : "unsupported";
                    JSObject out = new JSObject();
                    out.put("state", state);
                    main.post(onDevice::destroy);
                    call.resolve(out);
                }

                @Override
                public void onError(int error) {
                    JSObject out = new JSObject();
                    out.put("state", "unknown");
                    out.put("error", errorName(error));
                    main.post(onDevice::destroy);
                    call.resolve(out);
                }
            });
        });
    }

    /**
     * Download the offline Hindi pack (Android 14 and later report progress as "packProgress"
     * events). Resolves with "installed", "scheduled" (the phone will download it later, on Wi-Fi)
     * or an error name.
     */
    @PluginMethod
    public void downloadOfflinePack(PluginCall call) {
        if (Build.VERSION.SDK_INT < 33 || !SpeechRecognizer.isOnDeviceRecognitionAvailable(getContext())) {
            JSObject out = new JSObject();
            out.put("state", "unsupported");
            call.resolve(out);
            return;
        }
        main.post(() -> {
            SpeechRecognizer onDevice = SpeechRecognizer.createOnDeviceSpeechRecognizer(getContext());
            if (Build.VERSION.SDK_INT < 34) {
                onDevice.triggerModelDownload(hindi());       // Android 13: the phone shows its own progress
                main.post(onDevice::destroy);
                JSObject out = new JSObject();
                out.put("state", "scheduled");
                call.resolve(out);
                return;
            }
            onDevice.triggerModelDownload(hindi(), Runnable::run, new ModelDownloadListener() {
                private void done(String state) {
                    JSObject out = new JSObject();
                    out.put("state", state);
                    main.post(onDevice::destroy);
                    call.resolve(out);
                }

                @Override
                public void onProgress(int completedPercent) {
                    JSObject event = new JSObject();
                    event.put("percent", completedPercent);
                    notifyListeners("packProgress", event);
                }

                @Override public void onSuccess() { done("installed"); }
                @Override public void onScheduled() { done("scheduled"); }
                @Override public void onError(int error) { done(errorName(error)); }
            });
        });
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
