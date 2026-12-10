package in.onera.lekhasakhi.plugins;

import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.util.TypedValue;
import android.view.Gravity;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.annotation.OptIn;
import androidx.appcompat.app.AppCompatActivity;
import androidx.camera.core.CameraSelector;
import androidx.camera.core.ExperimentalGetImage;
import androidx.camera.core.ImageAnalysis;
import androidx.camera.core.ImageProxy;
import androidx.camera.core.Preview;
import androidx.camera.lifecycle.ProcessCameraProvider;
import androidx.camera.view.PreviewView;
import androidx.core.content.ContextCompat;

import com.google.common.util.concurrent.ListenableFuture;
import com.google.mlkit.vision.barcode.BarcodeScanner;
import com.google.mlkit.vision.barcode.BarcodeScannerOptions;
import com.google.mlkit.vision.barcode.BarcodeScanning;
import com.google.mlkit.vision.barcode.common.Barcode;
import com.google.mlkit.vision.common.InputImage;

import java.util.ArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * The camera, reading QR codes until it has every frame of one payload (QrFrames). ML Kit's
 * barcode model is bundled in the app, so this works with no network. Nothing is saved.
 */
public class QrScanActivity extends AppCompatActivity {
    public static final String PROMPT = "prompt";
    public static final String FRAMES = "frames";

    private final QrFrames frames = new QrFrames();
    private ExecutorService analysis;
    private BarcodeScanner scanner;
    private TextView progress;
    private boolean finished = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        PreviewView preview = new PreviewView(this);
        TextView prompt = text(getIntent().getStringExtra(PROMPT), 22);
        progress = text("", 18);
        Button cancel = new Button(this);
        cancel.setText("Band karein");
        cancel.setOnClickListener(v -> done(false));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.VERTICAL);
        bar.setBackgroundColor(Color.argb(170, 0, 0, 0));
        bar.setPadding(40, 40, 40, 40);
        bar.addView(prompt);
        bar.addView(progress);
        bar.addView(cancel);

        FrameLayout root = new FrameLayout(this);
        root.addView(preview);
        root.addView(bar, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM));
        setContentView(root);

        scanner = BarcodeScanning.getClient(new BarcodeScannerOptions.Builder()
            .setBarcodeFormats(Barcode.FORMAT_QR_CODE).build());
        analysis = Executors.newSingleThreadExecutor();
        ListenableFuture<ProcessCameraProvider> future = ProcessCameraProvider.getInstance(this);
        future.addListener(() -> {
            try {
                ProcessCameraProvider provider = future.get();
                Preview p = new Preview.Builder().build();
                p.setSurfaceProvider(preview.getSurfaceProvider());
                ImageAnalysis reader = new ImageAnalysis.Builder()
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build();
                reader.setAnalyzer(analysis, this::read);
                provider.unbindAll();
                provider.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, p, reader);
            } catch (Exception e) {
                done(false);
            }
        }, ContextCompat.getMainExecutor(this));
    }

    private TextView text(String value, int sp) {
        TextView t = new TextView(this);
        t.setText(value == null ? "" : value);
        t.setTextColor(Color.WHITE);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        return t;
    }

    @OptIn(markerClass = ExperimentalGetImage.class)
    private void read(ImageProxy image) {
        if (image.getImage() == null || finished) {
            image.close();
            return;
        }
        InputImage input = InputImage.fromMediaImage(image.getImage(), image.getImageInfo().getRotationDegrees());
        scanner.process(input)
            .addOnSuccessListener(codes -> {
                boolean changed = false;
                for (Barcode code : codes) changed |= frames.add(code.getRawValue());
                if (changed) {
                    int have = frames.have(), need = frames.need();
                    runOnUiThread(() -> progress.setText(need > 1 ? have + " / " + need : ""));
                }
                if (frames.complete()) runOnUiThread(() -> done(true));
            })
            .addOnCompleteListener(t -> image.close());
    }

    private void done(boolean ok) {
        if (finished) return;
        finished = true;
        Intent out = new Intent();
        if (ok) out.putStringArrayListExtra(FRAMES, new ArrayList<>(frames.all()));
        setResult(ok ? RESULT_OK : RESULT_CANCELED, out);
        finish();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (analysis != null) analysis.shutdown();
        if (scanner != null) scanner.close();
    }
}
