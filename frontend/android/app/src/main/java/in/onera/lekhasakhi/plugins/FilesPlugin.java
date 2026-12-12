package in.onera.lekhasakhi.plugins;

import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.util.Base64;

import androidx.core.content.FileProvider;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.regex.Pattern;

/**
 * A report the server made (a PDF, a CSV or a LokOS workbook), opened in the phone's own viewer or shared.
 * The file goes in the app's private cache, in one folder emptied before each new file, so a
 * passbook never stays on the phone longer than the next one (rule 6).
 */
@CapacitorPlugin(name = "Files")
public class FilesPlugin extends Plugin {
    static final Pattern SAFE_NAME = Pattern.compile("^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$");
    static final String[] TYPES = {"application/pdf", "text/csv", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"};
    static final int MAX_BYTES = 20 * 1024 * 1024;

    /** True for a plain file name with no folders, and one of the types this app makes. */
    public static boolean allowed(String name, String mime) {
        if (name == null || !SAFE_NAME.matcher(name).matches() || name.contains("..")) return false;
        for (String type : TYPES) if (type.equals(mime)) return true;
        return false;
    }

    @PluginMethod
    public void open(PluginCall call) {
        String name = call.getString("name");
        String mime = call.getString("mime");
        String data = call.getString("data");
        if (!allowed(name, mime) || data == null) {
            call.reject("not_allowed");
            return;
        }
        byte[] bytes;
        try {
            bytes = Base64.decode(data, Base64.DEFAULT);
        } catch (IllegalArgumentException e) {
            call.reject("bad_data");
            return;
        }
        if (bytes.length > MAX_BYTES) {
            call.reject("too_big");
            return;
        }
        File folder = new File(getContext().getCacheDir(), "reports");
        File[] old = folder.listFiles();
        if (old != null) for (File f : old) f.delete();
        if (!folder.isDirectory() && !folder.mkdirs()) {
            call.reject("no_space");
            return;
        }
        File file = new File(folder, name);
        try (FileOutputStream out = new FileOutputStream(file)) {
            out.write(bytes);
        } catch (IOException e) {
            call.reject("no_space");
            return;
        }
        Uri uri = FileProvider.getUriForFile(getContext(), getContext().getPackageName() + ".fileprovider", file);
        Intent view = new Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        Intent share = new Intent(Intent.ACTION_SEND).setType(mime).putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        Intent chooser = Intent.createChooser(view, name).putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{share});
        JSObject result = new JSObject();
        try {
            getActivity().startActivity(chooser);
            result.put("opened", true);
        } catch (ActivityNotFoundException e) {
            result.put("opened", false);
        }
        call.resolve(result);
    }
}
