package in.onera.lekhasakhi;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.Test;
import org.junit.runner.RunWith;

import in.onera.lekhasakhi.plugins.FilesPlugin;

/** The Files plugin writes only a plain file name of a type the app makes, never a path. */
@RunWith(AndroidJUnit4.class)
public class FilesTest {
    @Test
    public void onlyPlainNamesOfOurTypes() {
        assertTrue(FilesPlugin.allowed("passbook.pdf", "application/pdf"));
        assertTrue(FilesPlugin.allowed("meeting-3.csv", "text/csv"));
        assertTrue(FilesPlugin.allowed("lokos-cutoff.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"));
        assertFalse(FilesPlugin.allowed("../databases/x.pdf", "application/pdf"));
        assertFalse(FilesPlugin.allowed("a/b.pdf", "application/pdf"));
        assertFalse(FilesPlugin.allowed(".hidden.pdf", "application/pdf"));
        assertFalse(FilesPlugin.allowed("x..pdf", "application/pdf"));
        assertFalse(FilesPlugin.allowed("page.html", "text/html"));
        assertFalse(FilesPlugin.allowed(null, "application/pdf"));
    }
}
