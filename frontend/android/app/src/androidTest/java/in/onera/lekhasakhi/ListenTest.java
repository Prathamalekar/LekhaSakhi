package in.onera.lekhasakhi;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.os.Build;
import android.os.Bundle;
import android.speech.SpeechRecognizer;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.junit.Test;
import org.junit.runner.RunWith;

import in.onera.lekhasakhi.plugins.ListenPlugin;

/** The phone's speech recognizer: is there one, and does it have an on-device model. */
@RunWith(AndroidJUnit4.class)
public class ListenTest {

    @Test
    public void thePhoneHasARecognizerAndSaysWhetherItWorksOffline() {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        boolean available = SpeechRecognizer.isRecognitionAvailable(context);
        boolean onDevice = Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(context);
        Bundle report = new Bundle();
        report.putString("listen", "available=" + available + " onDevice=" + onDevice + " sdk=" + Build.VERSION.SDK_INT);
        InstrumentationRegistry.getInstrumentation().sendStatus(0, report);
        assertTrue("no speech recognizer on this phone", available);
    }

    @Test
    public void silenceIsNotAnError() {
        assertEquals("silence", ListenPlugin.errorName(SpeechRecognizer.ERROR_NO_MATCH));
        assertEquals("silence", ListenPlugin.errorName(SpeechRecognizer.ERROR_SPEECH_TIMEOUT));
        assertEquals("network", ListenPlugin.errorName(SpeechRecognizer.ERROR_NETWORK));
        assertEquals("language-unavailable", ListenPlugin.errorName(13));
    }
}
