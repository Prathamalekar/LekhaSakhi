package in.onera.lekhasakhi.plugins;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.util.Arrays;
import java.util.List;

/**
 * native/secureStore.ts on Android: get, set and remove small strings through SecureVault.
 * The web code may use only the names below (the session: device id, tokens and the kept "me");
 * the database key ("db_key") never leaves Java.
 */
@CapacitorPlugin(name = "SecureStore")
public class SecureStorePlugin extends Plugin {
    static final List<String> NAMES = Arrays.asList("session");

    private SecureVault vault() {
        return new SecureVault(getContext());
    }

    private String name(PluginCall call) {
        String key = call.getString("key");
        if (key == null || !NAMES.contains(key)) {
            call.reject("unknown name", "unknown_name");
            return null;
        }
        return key;
    }

    @PluginMethod
    public void get(PluginCall call) {
        String key = name(call);
        if (key == null) return;
        try {
            JSObject out = new JSObject();
            String value = vault().get(key);
            out.put("value", value == null ? JSObject.NULL : value);
            call.resolve(out);
        } catch (Exception e) {
            call.reject("could not read", "store_read_failed", e);
        }
    }

    @PluginMethod
    public void set(PluginCall call) {
        String key = name(call);
        if (key == null) return;
        String value = call.getString("value");
        if (value == null) {
            call.reject("no value", "no_value");
            return;
        }
        try {
            vault().set(key, value);
            call.resolve();
        } catch (Exception e) {
            call.reject("could not save", "store_write_failed", e);
        }
    }

    @PluginMethod
    public void remove(PluginCall call) {
        String key = name(call);
        if (key == null) return;
        vault().remove(key);
        call.resolve();
    }
}
