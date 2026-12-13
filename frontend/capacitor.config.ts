// The Android app (docs/ANDROID_APP.md section 5.2): the web build is bundled into the app, not
// loaded from the server. The page's own origin is https://localhost; the server's address is
// built in from VITE_SERVER_URL (api/client.ts), and the server allows this origin (APP_ORIGINS).
import type { CapacitorConfig } from '@capacitor/cli'

const config: CapacitorConfig = {
  appId: 'in.onera.lekhasakhi',
  appName: 'Lekha Sakhi',
  webDir: 'dist',
  // Capacitor would log every plugin call and its answer (names, amounts, tokens) to the phone's
  // system log in debug builds. Never log amounts together with names: no plugin logging at all.
  loggingBehavior: 'none',
  android: {
    // Content from the page is never mixed with plain http, and the WebView is not debuggable
    // in a release build (Capacitor's default follows the build type).
    allowMixedContent: false,
    captureInput: false,
  },
  server: {
    androidScheme: 'https',
  },
  plugins: {
    // The page is light: dark clock and icons on it, even when the phone is in dark mode
    // (Capacitor's default follows the phone, and white icons on ivory cannot be read).
    SystemBars: { style: 'LIGHT' },
  },
}

export default config
