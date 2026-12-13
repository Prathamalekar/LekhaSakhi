package in.onera.lekhasakhi;

import android.graphics.Color;
import android.os.Bundle;
import android.view.View;
import androidx.activity.EdgeToEdge;
import androidx.activity.SystemBarStyle;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import com.getcapacitor.BridgeActivity;

import in.onera.lekhasakhi.plugins.DeviceKeyPlugin;
import in.onera.lekhasakhi.plugins.FilesPlugin;
import in.onera.lekhasakhi.plugins.ListenPlugin;
import in.onera.lekhasakhi.plugins.LocalDbPlugin;
import in.onera.lekhasakhi.plugins.PasskeysPlugin;
import in.onera.lekhasakhi.plugins.QrScannerPlugin;
import in.onera.lekhasakhi.plugins.SpeechPlugin;
import in.onera.lekhasakhi.plugins.SecureStorePlugin;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        // Our own plugins (docs/ANDROID_APP.md section 6), registered before the bridge starts.
        registerPlugin(DeviceKeyPlugin.class);
        registerPlugin(SecureStorePlugin.class);
        registerPlugin(LocalDbPlugin.class);
        registerPlugin(QrScannerPlugin.class);
        registerPlugin(PasskeysPlugin.class);
        registerPlugin(SpeechPlugin.class);
        registerPlugin(ListenPlugin.class);
        registerPlugin(FilesPlugin.class);
        super.onCreate(savedInstanceState);
        // Always dark icons on the app's light page, even when the phone is in dark mode (the default
        // follows the phone, and white icons on ivory cannot be read).
        EdgeToEdge.enable(this, SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
            SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT));
        keepClearOfSystemBars();
    }

    /** The page never draws under the clock or the navigation buttons: its container is padded by the
     *  system bars (and a camera cutout), with the app's ivory behind them and dark icons on top. */
    private void keepClearOfSystemBars() {
        View page = (View) getBridge().getWebView().getParent();
        page.setBackgroundColor(Color.parseColor("#F7F8F4"));
        WindowCompat.getInsetsController(getWindow(), getWindow().getDecorView()).setAppearanceLightStatusBars(true);
        WindowCompat.getInsetsController(getWindow(), getWindow().getDecorView()).setAppearanceLightNavigationBars(true);
        ViewCompat.setOnApplyWindowInsetsListener(page, (view, insets) -> {
            Insets bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout());
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            return WindowInsetsCompat.CONSUMED;
        });
    }
}
