package in.onera.lekhasakhi.plugins;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * native/db.ts on Android: run({statements: [{sql, params}]}) in one transaction, and
 * all({sql, params}) for rows. The database is opened (and its key made) on first use.
 */
@CapacitorPlugin(name = "LocalDb")
public class LocalDbPlugin extends Plugin {

    @PluginMethod
    public void run(PluginCall call) {
        JSArray list = call.getArray("statements");
        if (list == null) {
            call.reject("no statements", "no_statements");
            return;
        }
        try {
            List<LocalDb.Statement> statements = new ArrayList<>();
            for (int i = 0; i < list.length(); i++) {
                JSONObject s = list.getJSONObject(i);
                statements.add(new LocalDb.Statement(s.getString("sql"), params(s.optJSONArray("params"))));
            }
            LocalDb.run(getContext(), statements);
            call.resolve();
        } catch (Exception e) {
            call.reject(String.valueOf(e.getMessage()), "db_failed", e);
        }
    }

    @PluginMethod
    public void all(PluginCall call) {
        String sql = call.getString("sql");
        if (sql == null) {
            call.reject("no sql", "no_sql");
            return;
        }
        try {
            JSArray rows = new JSArray();
            for (Map<String, Object> row : LocalDb.all(getContext(), sql, params(call.getArray("params")))) {
                JSObject r = new JSObject();
                for (Map.Entry<String, Object> e : row.entrySet()) r.put(e.getKey(), e.getValue() == null ? JSONObject.NULL : e.getValue());
                rows.put(r);
            }
            call.resolve(new JSObject().put("rows", rows));
        } catch (Exception e) {
            call.reject(String.valueOf(e.getMessage()), "db_failed", e);
        }
    }

    /** Close and delete the database and its key (a revoked phone). */
    @PluginMethod
    public void destroy(PluginCall call) {
        LocalDb.destroy(getContext());
        call.resolve();
    }

    static Object[] params(JSONArray list) throws JSONException {
        if (list == null) return new Object[0];
        Object[] out = new Object[list.length()];
        for (int i = 0; i < list.length(); i++) {
            Object v = list.get(i);
            if (v == JSONObject.NULL) out[i] = null;
            else if (v instanceof Boolean) out[i] = ((Boolean) v) ? 1L : 0L;
            else if (v instanceof Integer || v instanceof Long) out[i] = ((Number) v).longValue();
            else if (v instanceof Number) out[i] = ((Number) v).doubleValue();
            else if (v instanceof String) out[i] = v;
            else throw new JSONException("parameter " + i + " is not a string, number or null");
        }
        return out;
    }
}
