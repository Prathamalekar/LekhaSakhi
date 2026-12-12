package in.onera.lekhasakhi.plugins;

import android.Manifest;
import android.content.Intent;

import androidx.activity.result.ActivityResult;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.util.ArrayList;

/** native/qr.ts scanFrames on Android: asks for the camera once, then QrScanActivity reads. */
@CapacitorPlugin(name = "QrScanner", permissions = {
    @Permission(alias = "camera", strings = { Manifest.permission.CAMERA })
})
public class QrScannerPlugin extends Plugin {

    @PluginMethod
    public void scan(PluginCall call) {
        if (getPermissionState("camera") != PermissionState.GRANTED) {
            requestPermissionForAlias("camera", call, "cameraAnswered");
            return;
        }
        open(call);
    }

    @PermissionCallback
    private void cameraAnswered(PluginCall call) {
        if (getPermissionState("camera") == PermissionState.GRANTED) open(call);
        else call.reject("Camera ki ijaazat nahi mili.", "camera_denied");
    }

    private void open(PluginCall call) {
        Intent intent = new Intent(getContext(), QrScanActivity.class);
        intent.putExtra(QrScanActivity.PROMPT, call.getString("prompt", "QR ko camera ke saamne rakhiye"));
        startActivityForResult(call, intent, "scanned");
    }

    @ActivityCallback
    private void scanned(PluginCall call, ActivityResult result) {
        if (call == null) return;
        JSObject out = new JSObject();
        ArrayList<String> frames = result.getData() == null ? null
            : result.getData().getStringArrayListExtra(QrScanActivity.FRAMES);
        boolean ok = result.getResultCode() == android.app.Activity.RESULT_OK && frames != null && !frames.isEmpty();
        out.put("cancelled", !ok);
        out.put("frames", ok ? new JSArray(frames) : new JSArray());
        call.resolve(out);
    }
}
