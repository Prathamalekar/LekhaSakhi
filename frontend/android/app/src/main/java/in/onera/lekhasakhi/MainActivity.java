package in.onera.lekhasakhi;

import android.os.Bundle;
import androidx.activity.EdgeToEdge;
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
        EdgeToEdge.enable(this);
    }
}
