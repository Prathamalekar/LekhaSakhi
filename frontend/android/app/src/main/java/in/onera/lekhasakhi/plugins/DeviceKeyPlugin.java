package in.onera.lekhasakhi.plugins;

import android.util.Base64;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.nio.charset.StandardCharsets;
import java.security.Signature;
import java.util.Arrays;
import java.util.List;

/**
 * native/deviceKey.ts on Android: the phone's P-256 key in the Keystore.
 *
 * - ensure(): {publicKey}, the SubjectPublicKeyInfo DER as base64url.
 * - sign({prefix, data}): ECDSA-SHA256 over prefix + data, DER, base64url. Only the two prefixes
 *   below are signed; this check is here, not only in the web code, so nothing in the WebView can
 *   make the key sign anything else.
 */
@CapacitorPlugin(name = "DeviceKey")
public class DeviceKeyPlugin extends Plugin {
    public static final List<String> PREFIXES = Arrays.asList("lekhasakhi:device:", "lekhasakhi:event:");

    @PluginMethod
    public void ensure(PluginCall call) {
        try {
            JSObject out = new JSObject();
            out.put("publicKey", b64url(Keys.devicePublic(getContext()).getEncoded()));
            call.resolve(out);
        } catch (Exception e) {
            call.reject("device key unavailable", "device_key_unavailable", e);
        }
    }

    @PluginMethod
    public void sign(PluginCall call) {
        String prefix = call.getString("prefix");
        String data = call.getString("data");
        if (prefix == null || !PREFIXES.contains(prefix)) {
            call.reject("this key signs only lekhasakhi:device: and lekhasakhi:event:", "unknown_prefix");
            return;
        }
        if (data == null) {
            call.reject("nothing to sign", "no_data");
            return;
        }
        try {
            call.resolve(new JSObject().put("signature", b64url(signWith(prefix, fromB64url(data)))));
        } catch (IllegalArgumentException e) {
            call.reject("data is not base64url", "bad_data");
        } catch (Exception e) {
            call.reject("could not sign", "sign_failed", e);
        }
    }

    /** Forget the key: a revoked or reset phone is enrolled again with a new one. */
    @PluginMethod
    public void forget(PluginCall call) {
        try {
            Keys.forgetDevice();
            call.resolve();
        } catch (Exception e) {
            call.reject("could not forget the key", "forget_failed", e);
        }
    }

    byte[] signWith(String prefix, byte[] data) throws Exception {
        return signBytes(getContext(), prefix, data);
    }

    public static byte[] signBytes(android.content.Context context, String prefix, byte[] data) throws Exception {
        if (!PREFIXES.contains(prefix)) throw new IllegalArgumentException("unknown prefix");
        byte[] head = prefix.getBytes(StandardCharsets.UTF_8);
        byte[] message = new byte[head.length + data.length];
        System.arraycopy(head, 0, message, 0, head.length);
        System.arraycopy(data, 0, message, head.length, data.length);
        Signature s = Signature.getInstance("SHA256withECDSA");
        s.initSign(Keys.devicePrivate(context));
        s.update(message);
        return s.sign();
    }

    static String b64url(byte[] bytes) {
        return Base64.encodeToString(bytes, Base64.URL_SAFE | Base64.NO_PADDING | Base64.NO_WRAP);
    }

    static byte[] fromB64url(String text) {
        return Base64.decode(text, Base64.URL_SAFE | Base64.NO_PADDING | Base64.NO_WRAP);
    }
}
