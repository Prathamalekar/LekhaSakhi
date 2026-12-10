package in.onera.lekhasakhi.plugins;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Base64;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Small values kept between starts (tokens, the kept "me", the database key), each encrypted with
 * the Keystore's AES-256-GCM key and stored in app-private preferences. The value's name is the
 * GCM associated data, so a value copied under another name does not decrypt.
 * Never in localStorage, never in the SQLite file (docs/ANDROID_APP.md section 6).
 */
public final class SecureVault {
    private static final String FILE = "lekhasakhi.secure";
    private static final int IV_BYTES = 12;
    private static final int TAG_BITS = 128;

    private final Context context;

    public SecureVault(Context context) {
        this.context = context.getApplicationContext();
    }

    private SharedPreferences prefs() {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    public synchronized byte[] getBytes(String name) throws Exception {
        String stored = prefs().getString(name, null);
        if (stored == null) return null;
        byte[] all = Base64.decode(stored, Base64.NO_WRAP);
        if (all.length <= IV_BYTES) throw new IllegalStateException("stored value too short");
        ByteBuffer buf = ByteBuffer.wrap(all);
        byte[] iv = new byte[IV_BYTES];
        buf.get(iv);
        byte[] sealed = new byte[buf.remaining()];
        buf.get(sealed);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, Keys.storeKey(context), new GCMParameterSpec(TAG_BITS, iv));
        cipher.updateAAD(name.getBytes(StandardCharsets.UTF_8));
        return cipher.doFinal(sealed);
    }

    public synchronized void setBytes(String name, byte[] value) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, Keys.storeKey(context));   // the Keystore picks the IV
        cipher.updateAAD(name.getBytes(StandardCharsets.UTF_8));
        byte[] sealed = cipher.doFinal(value);
        byte[] iv = cipher.getIV();
        byte[] all = ByteBuffer.allocate(iv.length + sealed.length).put(iv).put(sealed).array();
        if (!prefs().edit().putString(name, Base64.encodeToString(all, Base64.NO_WRAP)).commit()) {
            throw new IllegalStateException("could not save " + name);
        }
    }

    public String get(String name) throws Exception {
        byte[] raw = getBytes(name);
        return raw == null ? null : new String(raw, StandardCharsets.UTF_8);
    }

    public void set(String name, String value) throws Exception {
        setBytes(name, value.getBytes(StandardCharsets.UTF_8));
    }

    public synchronized void remove(String name) {
        prefs().edit().remove(name).commit();
    }

    /** Everything kept: tokens, the kept "me" and the database key. */
    public synchronized void clear() {
        prefs().edit().clear().commit();
    }
}
