package in.onera.lekhasakhi;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertThrows;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import net.zetetic.database.sqlcipher.SQLiteDatabase;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;

import java.io.File;
import java.io.FileInputStream;
import java.nio.charset.StandardCharsets;
import java.security.PublicKey;
import java.security.Signature;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;

import in.onera.lekhasakhi.plugins.DeviceKeyPlugin;
import in.onera.lekhasakhi.plugins.Keys;
import in.onera.lekhasakhi.plugins.LocalDb;
import in.onera.lekhasakhi.plugins.SecureVault;

/** The native layer on a real phone: the device key, the secure store and the encrypted database. */
@RunWith(AndroidJUnit4.class)
public class NativeTest {
    private Context context;

    @Before
    public void setUp() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext();
    }

    @Test
    public void deviceKeySignsOnlyItsTwoPrefixesAndTheSignatureVerifies() throws Exception {
        PublicKey pub = Keys.devicePublic(context);
        assertEquals("EC", pub.getAlgorithm());
        byte[] data = "challenge".getBytes(StandardCharsets.UTF_8);
        for (String prefix : DeviceKeyPlugin.PREFIXES) {
            byte[] sig = DeviceKeyPlugin.signBytes(context, prefix, data);
            Signature v = Signature.getInstance("SHA256withECDSA");
            v.initVerify(pub);
            v.update((prefix + "challenge").getBytes(StandardCharsets.UTF_8));
            assertTrue(v.verify(sig));
        }
        assertThrows(IllegalArgumentException.class,
            () -> DeviceKeyPlugin.signBytes(context, "lekhasakhi:other:", data));
        // The same key every time: the server knows the phone by it.
        assertArrayEquals(pub.getEncoded(), Keys.devicePublic(context).getEncoded());
    }

    @Test
    public void secureVaultKeepsValuesEncryptedAndBoundToTheirName() throws Exception {
        SecureVault vault = new SecureVault(context);
        vault.set("test_a", "{\"token\":\"secret-token\"}");
        assertEquals("{\"token\":\"secret-token\"}", vault.get("test_a"));
        SharedPreferences prefs = context.getSharedPreferences("lekhasakhi.secure", Context.MODE_PRIVATE);
        String stored = prefs.getString("test_a", "");
        assertFalse(stored.contains("secret"));
        // The same sealed value under another name does not open.
        prefs.edit().putString("test_b", stored).commit();
        assertThrows(Exception.class, () -> vault.get("test_b"));
        vault.remove("test_a");
        vault.remove("test_b");
        assertNull(vault.get("test_a"));
    }

    @Test
    public void databaseIsEncryptedOnDiskAndUnreadableWithAnotherKey() throws Exception {
        LocalDb.run(context, Arrays.asList(
            new LocalDb.Statement("CREATE TABLE IF NOT EXISTS t_native (id TEXT PRIMARY KEY, n INTEGER, x REAL, s TEXT)", null),
            new LocalDb.Statement("INSERT OR REPLACE INTO t_native VALUES (?, ?, ?, ?)", new Object[]{"a", 42L, 1.5, null})));
        List<Map<String, Object>> rows = LocalDb.all(context, "SELECT * FROM t_native WHERE id = ?", new Object[]{"a"});
        assertEquals(1, rows.size());
        assertEquals(42L, rows.get(0).get("n"));
        assertEquals(1.5, (Double) rows.get(0).get("x"), 0);
        assertNull(rows.get(0).get("s"));

        // A failed statement undoes the whole batch.
        assertThrows(Exception.class, () -> LocalDb.run(context, Arrays.asList(
            new LocalDb.Statement("INSERT INTO t_native VALUES ('b', 1, 0, 'x')", null),
            new LocalDb.Statement("INSERT INTO no_such_table VALUES (1)", null))));
        assertEquals(0, LocalDb.all(context, "SELECT * FROM t_native WHERE id = 'b'", null).size());

        File file = context.getDatabasePath(LocalDb.FILE);
        byte[] head = new byte[16];
        try (FileInputStream in = new FileInputStream(file)) {
            assertEquals(16, in.read(head));
        }
        assertFalse(new String(head, StandardCharsets.US_ASCII).startsWith("SQLite format 3"));

        byte[] wrong = ("x'" + String.join("", Collections.nCopies(64, "0")) + "'").getBytes(StandardCharsets.US_ASCII);
        assertThrows(Exception.class, () -> {
            SQLiteDatabase other = SQLiteDatabase.openDatabase(file.getAbsolutePath(), wrong, null,
                SQLiteDatabase.OPEN_READONLY, null, null);
            try {
                other.rawQuery("SELECT count(*) FROM sqlite_master", new Object[0]).close();
            } finally {
                other.close();
            }
        });
        LocalDb.run(context, Collections.singletonList(new LocalDb.Statement("DROP TABLE t_native", null)));
    }
}
