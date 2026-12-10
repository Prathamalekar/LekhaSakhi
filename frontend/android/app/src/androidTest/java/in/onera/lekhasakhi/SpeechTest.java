package in.onera.lekhasakhi;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;

import android.content.Context;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;
import android.speech.tts.Voice;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import in.onera.lekhasakhi.plugins.SpeechPlugin;

/** The phone's speech engine: which Hindi voices it has, and that none we use needs the network. */
@RunWith(AndroidJUnit4.class)
public class SpeechTest {

    @Test
    public void onlyOnDeviceHindiVoicesAreUsable() throws Exception {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        CountDownLatch ready = new CountDownLatch(1);
        AtomicInteger status = new AtomicInteger(-99);
        TextToSpeech[] tts = new TextToSpeech[1];
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() ->
            tts[0] = new TextToSpeech(context, s -> { status.set(s); ready.countDown(); }));
        ready.await(20, TimeUnit.SECONDS);
        assertEquals(TextToSpeech.SUCCESS, status.get());
        int hindi = 0, usable = 0;
        for (Voice v : tts[0].getVoices()) {
            if (!"hi".equals(v.getLocale().getLanguage())) continue;
            hindi++;
            if (SpeechPlugin.usable(v)) {
                usable++;
                assertFalse(v.isNetworkConnectionRequired());
            }
        }
        Bundle report = new Bundle();
        report.putString("speech", "engine=" + tts[0].getDefaultEngine() + " hindi=" + hindi + " usable=" + usable);
        InstrumentationRegistry.getInstrumentation().sendStatus(0, report);
        tts[0].shutdown();
    }
}
