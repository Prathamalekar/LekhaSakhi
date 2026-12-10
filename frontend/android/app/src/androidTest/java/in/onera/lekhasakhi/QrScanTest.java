package in.onera.lekhasakhi;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.graphics.Bitmap;
import android.graphics.Color;

import androidx.test.ext.junit.runners.AndroidJUnit4;

import com.google.android.gms.tasks.Tasks;
import com.google.mlkit.vision.barcode.BarcodeScanner;
import com.google.mlkit.vision.barcode.BarcodeScannerOptions;
import com.google.mlkit.vision.barcode.BarcodeScanning;
import com.google.mlkit.vision.barcode.common.Barcode;
import com.google.mlkit.vision.common.InputImage;
import com.google.zxing.BarcodeFormat;
import com.google.zxing.EncodeHintType;
import com.google.zxing.common.BitMatrix;
import com.google.zxing.qrcode.QRCodeWriter;
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.util.Collections;
import java.util.List;

import in.onera.lekhasakhi.plugins.QrFrames;

/** The scanner on a real phone: ML Kit (bundled, no network) reads a full 600-character frame. */
@RunWith(AndroidJUnit4.class)
public class QrScanTest {

    private static String frame(int n, int total, String crc) {
        StringBuilder data = new StringBuilder();
        for (int i = 0; data.length() < 600; i++) data.append("AbCd-_0123456789xyz".charAt(i % 19));
        return "LS1:" + n + "/" + total + ":" + crc + ":" + data;
    }

    private static Bitmap draw(String text) throws Exception {
        BitMatrix m = new QRCodeWriter().encode(text, BarcodeFormat.QR_CODE, 900, 900,
            Collections.singletonMap(EncodeHintType.ERROR_CORRECTION, ErrorCorrectionLevel.M));
        Bitmap b = Bitmap.createBitmap(m.getWidth(), m.getHeight(), Bitmap.Config.ARGB_8888);
        for (int y = 0; y < m.getHeight(); y++)
            for (int x = 0; x < m.getWidth(); x++) b.setPixel(x, y, m.get(x, y) ? Color.BLACK : Color.WHITE);
        return b;
    }

    @Test
    public void mlKitReadsAFullFrameAndTheCollectorKeepsIt() throws Exception {
        String text = frame(1, 2, "0123abcd");
        BarcodeScanner scanner = BarcodeScanning.getClient(new BarcodeScannerOptions.Builder()
            .setBarcodeFormats(Barcode.FORMAT_QR_CODE).build());
        List<Barcode> codes = Tasks.await(scanner.process(InputImage.fromBitmap(draw(text), 0)));
        scanner.close();
        assertEquals(1, codes.size());
        assertEquals(text, codes.get(0).getRawValue());

        QrFrames frames = new QrFrames();
        assertTrue(frames.add(codes.get(0).getRawValue()));
        assertFalse(frames.add(text));
        assertFalse(frames.add("not ours"));
        assertFalse(frames.complete());
        assertTrue(frames.add(frame(2, 2, "0123abcd")));
        assertTrue(frames.complete());
        assertEquals(2, frames.all().size());
        // A frame of another payload starts over.
        assertTrue(frames.add(frame(1, 3, "ffffffff")));
        assertEquals(1, frames.have());
        assertEquals(3, frames.need());
    }
}
