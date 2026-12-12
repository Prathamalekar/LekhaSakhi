package in.onera.lekhasakhi.plugins;

import android.content.pm.PackageManager;
import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.security.keystore.StrongBoxUnavailableException;

import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.PublicKey;
import java.security.spec.ECGenParameterSpec;

import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;

/**
 * The two keys this app keeps in the Android Keystore (docs/ANDROID_APP.md section 6). Neither can
 * leave the phone, and StrongBox holds them where the phone has one.
 *
 * - lekhasakhi-device: P-256, signs sign-in challenges and events. No fingerprint needed to use it,
 *   because the phone itself is the factor and sign-in must be silent.
 * - lekhasakhi-store: AES-256-GCM, encrypts what SecureVault keeps (tokens, the database key).
 */
public final class Keys {
    public static final String DEVICE = "lekhasakhi-device";
    public static final String STORE = "lekhasakhi-store";
    private static final String KEYSTORE = "AndroidKeyStore";

    private Keys() {}

    private static KeyStore keystore() throws Exception {
        KeyStore ks = KeyStore.getInstance(KEYSTORE);
        ks.load(null);
        return ks;
    }

    private static boolean hasStrongBox(Context context) {
        return context.getPackageManager().hasSystemFeature(PackageManager.FEATURE_STRONGBOX_KEYSTORE);
    }

    /** The device key's private half, made once. */
    public static synchronized PrivateKey devicePrivate(Context context) throws Exception {
        KeyStore ks = keystore();
        if (!ks.containsAlias(DEVICE)) makeDeviceKey(context);
        return (PrivateKey) keystore().getKey(DEVICE, null);
    }

    /** The device key's public half (made if missing). */
    public static synchronized PublicKey devicePublic(Context context) throws Exception {
        devicePrivate(context);
        return keystore().getCertificate(DEVICE).getPublicKey();
    }

    private static void makeDeviceKey(Context context) throws Exception {
        boolean strong = hasStrongBox(context);
        try {
            generateDevice(strong);
        } catch (StrongBoxUnavailableException e) {
            generateDevice(false);
        }
    }

    private static void generateDevice(boolean strongBox) throws Exception {
        KeyGenParameterSpec.Builder spec = new KeyGenParameterSpec.Builder(DEVICE, KeyProperties.PURPOSE_SIGN)
            .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
            .setDigests(KeyProperties.DIGEST_SHA256)
            .setUserAuthenticationRequired(false);
        if (strongBox) spec.setIsStrongBoxBacked(true);
        KeyPairGenerator gen = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, KEYSTORE);
        gen.initialize(spec.build());
        gen.generateKeyPair();
    }

    /** The secure store's AES key, made once. */
    public static synchronized SecretKey storeKey(Context context) throws Exception {
        KeyStore ks = keystore();
        if (!ks.containsAlias(STORE)) {
            boolean strong = hasStrongBox(context);
            try {
                generateStore(strong);
            } catch (StrongBoxUnavailableException e) {
                generateStore(false);
            }
        }
        return (SecretKey) keystore().getKey(STORE, null);
    }

    private static void generateStore(boolean strongBox) throws Exception {
        KeyGenParameterSpec.Builder spec = new KeyGenParameterSpec.Builder(
                STORE, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .setRandomizedEncryptionRequired(true)
            .setUserAuthenticationRequired(false);
        if (strongBox) spec.setIsStrongBoxBacked(true);
        KeyGenerator gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE);
        gen.init(spec.build());
        gen.generateKey();
    }

    /** A revoked or reset phone forgets its device key; it must be enrolled again with a new one. */
    public static synchronized void forgetDevice() throws Exception {
        KeyStore ks = keystore();
        if (ks.containsAlias(DEVICE)) ks.deleteEntry(DEVICE);
    }
}
