package in.onera.lekhasakhi.plugins;

import android.content.Context;
import android.database.Cursor;

import net.zetetic.database.sqlcipher.SQLiteDatabase;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The phone's database, lekhasakhi.db, encrypted with SQLCipher (docs/ANDROID_APP.md section 7.1).
 * Its key is 32 random bytes made on first run and kept in SecureVault as "db_key"; it never goes
 * to the web code. The file on disk is unreadable without it.
 */
public final class LocalDb {
    public static final String FILE = "lekhasakhi.db";
    static final String KEY_NAME = "db_key";

    private static SQLiteDatabase open;
    private static boolean loaded;

    private LocalDb() {}

    /** A statement and its parameters (String, Long, Double or null). */
    public static final class Statement {
        final String sql;
        final Object[] params;

        public Statement(String sql, Object[] params) {
            this.sql = sql;
            this.params = params == null ? new Object[0] : params;
        }
    }

    public static synchronized SQLiteDatabase db(Context context) throws Exception {
        if (open != null && open.isOpen()) return open;
        if (!loaded) {
            System.loadLibrary("sqlcipher");
            loaded = true;
        }
        File file = context.getDatabasePath(FILE);
        File dir = file.getParentFile();
        if (dir != null && !dir.exists() && !dir.mkdirs()) throw new IllegalStateException("no database folder");
        byte[] key = key(context);
        // A raw 256-bit key, x'...', so SQLCipher uses it as it is (no passphrase stretching).
        byte[] raw = ("x'" + hex(key) + "'").getBytes(StandardCharsets.US_ASCII);
        open = SQLiteDatabase.openOrCreateDatabase(file.getAbsolutePath(), raw, null, null, null);
        java.util.Arrays.fill(raw, (byte) 0);
        java.util.Arrays.fill(key, (byte) 0);
        return open;
    }

    private static byte[] key(Context context) throws Exception {
        SecureVault vault = new SecureVault(context);
        byte[] key = vault.getBytes(KEY_NAME);
        if (key != null) return key;
        File file = context.getDatabasePath(FILE);
        if (file.exists()) {
            // A file without its key can never be read again: start a new one (the server has the books).
            if (!file.delete()) throw new IllegalStateException("could not remove an unreadable database");
        }
        key = new byte[32];
        new SecureRandom().nextBytes(key);
        vault.setBytes(KEY_NAME, key);
        return key;
    }

    /** Run the statements in one transaction: all of them, or none. */
    public static synchronized void run(Context context, List<Statement> statements) throws Exception {
        SQLiteDatabase db = db(context);
        db.beginTransaction();
        try {
            for (Statement s : statements) db.execSQL(s.sql, s.params);
            db.setTransactionSuccessful();
        } finally {
            db.endTransaction();
        }
    }

    /** Every row of a query, as column name to value (String, Long, Double or null). */
    public static synchronized List<Map<String, Object>> all(Context context, String sql, Object[] params) throws Exception {
        SQLiteDatabase db = db(context);
        List<Map<String, Object>> rows = new ArrayList<>();
        try (Cursor c = db.rawQuery(sql, params == null ? new Object[0] : params)) {
            int n = c.getColumnCount();
            while (c.moveToNext()) {
                Map<String, Object> row = new LinkedHashMap<>();
                for (int i = 0; i < n; i++) {
                    switch (c.getType(i)) {
                        case Cursor.FIELD_TYPE_NULL: row.put(c.getColumnName(i), null); break;
                        case Cursor.FIELD_TYPE_INTEGER: row.put(c.getColumnName(i), c.getLong(i)); break;
                        case Cursor.FIELD_TYPE_FLOAT: row.put(c.getColumnName(i), c.getDouble(i)); break;
                        case Cursor.FIELD_TYPE_STRING: row.put(c.getColumnName(i), c.getString(i)); break;
                        default: throw new IllegalStateException("blobs are not kept here");
                    }
                }
                rows.add(row);
            }
        }
        return rows;
    }

    /** Close and delete the database and its key (a revoked phone). */
    public static synchronized void destroy(Context context) {
        if (open != null) {
            open.close();
            open = null;
        }
        context.deleteDatabase(FILE);
        new SecureVault(context).remove(KEY_NAME);
    }

    static String hex(byte[] bytes) {
        StringBuilder sb = new StringBuilder(bytes.length * 2);
        for (byte b : bytes) sb.append(String.format("%02x", b & 0xff));
        return sb.toString();
    }
}
