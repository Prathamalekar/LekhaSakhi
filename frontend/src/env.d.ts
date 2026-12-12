// Settings built into the web app by Vite.
interface ImportMetaEnv {
  /** The server's address for the Android app, e.g. https://lekhasakhi.onera.in. Unset in the browser. */
  readonly VITE_SERVER_URL?: string
  /** The passkeys' site (WebAuthn rp id). Unset: the server's host, or this page's in a browser. */
  readonly VITE_RP_ID?: string
}
