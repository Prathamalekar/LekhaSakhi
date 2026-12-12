package in.onera.lekhasakhi.plugins;

import androidx.credentials.CreateCredentialResponse;
import androidx.credentials.CreatePublicKeyCredentialRequest;
import androidx.credentials.CreatePublicKeyCredentialResponse;
import androidx.credentials.CredentialManager;
import androidx.credentials.CredentialManagerCallback;
import androidx.credentials.GetCredentialRequest;
import androidx.credentials.GetCredentialResponse;
import androidx.credentials.GetPublicKeyCredentialOption;
import androidx.credentials.PublicKeyCredential;
import androidx.credentials.exceptions.CreateCredentialCancellationException;
import androidx.credentials.exceptions.CreateCredentialException;
import androidx.credentials.exceptions.GetCredentialCancellationException;
import androidx.credentials.exceptions.GetCredentialException;
import androidx.credentials.exceptions.NoCredentialException;
import androidx.credentials.exceptions.domerrors.InvalidStateError;
import androidx.credentials.exceptions.publickeycredential.CreatePublicKeyCredentialDomException;
import androidx.core.content.ContextCompat;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * native/passkeys.ts on Android (D3): Credential Manager takes WebAuthn's options as JSON and
 * gives the credential as JSON, the same shapes the browser uses. Android reports the origin
 * android:apk-key-hash:<the app's signing certificate>, which the server accepts once
 * ANDROID_CERT_FINGERPRINTS names it, and the site's assetlinks.json names this app.
 */
@CapacitorPlugin(name = "Passkeys")
public class PasskeysPlugin extends Plugin {

    private CredentialManager manager() {
        return CredentialManager.create(getContext());
    }

    private static JSObject answer(String json, boolean cancelled) {
        JSObject out = new JSObject();
        out.put("responseJson", json == null ? "" : json);
        out.put("cancelled", cancelled);
        return out;
    }

    @PluginMethod
    public void create(PluginCall call) {
        String request = call.getString("requestJson");
        if (request == null) {
            call.reject("no request", "no_request");
            return;
        }
        manager().createCredentialAsync(getActivity(), new CreatePublicKeyCredentialRequest(request), null,
            ContextCompat.getMainExecutor(getContext()),
            new CredentialManagerCallback<CreateCredentialResponse, CreateCredentialException>() {
                @Override
                public void onResult(CreateCredentialResponse result) {
                    if (result instanceof CreatePublicKeyCredentialResponse) {
                        call.resolve(answer(((CreatePublicKeyCredentialResponse) result).getRegistrationResponseJson(), false));
                    } else {
                        call.reject("not a passkey", "passkey_failed");
                    }
                }

                @Override
                public void onError(CreateCredentialException e) {
                    if (e instanceof CreateCredentialCancellationException) call.resolve(answer(null, true));
                    else if (alreadyHere(e)) call.reject("passkey already on this phone", "already_here");
                    else call.reject(String.valueOf(e.getMessage()), "passkey_failed");
                }
            });
    }

    /** The server lists her passkeys as excluded, and one of them is on this phone already. */
    private static boolean alreadyHere(CreateCredentialException e) {
        return e instanceof CreatePublicKeyCredentialDomException
            && ((CreatePublicKeyCredentialDomException) e).getDomError() instanceof InvalidStateError;
    }

    @PluginMethod
    public void get(PluginCall call) {
        String request = call.getString("requestJson");
        if (request == null) {
            call.reject("no request", "no_request");
            return;
        }
        GetCredentialRequest ask = new GetCredentialRequest.Builder()
            .addCredentialOption(new GetPublicKeyCredentialOption(request)).build();
        manager().getCredentialAsync(getActivity(), ask, null, ContextCompat.getMainExecutor(getContext()),
            new CredentialManagerCallback<GetCredentialResponse, GetCredentialException>() {
                @Override
                public void onResult(GetCredentialResponse result) {
                    if (result.getCredential() instanceof PublicKeyCredential) {
                        call.resolve(answer(((PublicKeyCredential) result.getCredential()).getAuthenticationResponseJson(), false));
                    } else {
                        call.reject("not a passkey", "passkey_failed");
                    }
                }

                @Override
                public void onError(GetCredentialException e) {
                    if (e instanceof GetCredentialCancellationException) call.resolve(answer(null, true));
                    else if (e instanceof NoCredentialException) call.reject("no passkey for her here", "not_here");
                    else call.reject(String.valueOf(e.getMessage()), "passkey_failed");
                }
            });
    }
}
