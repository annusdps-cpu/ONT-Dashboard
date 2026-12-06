package io.github.annusdpscpu.ontdashboard;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.CancellationSignal;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import android.webkit.WebView;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.LinkedHashMap;
import java.util.Map;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Optional encrypted vault for the router password.
 *
 * <p>The password is encrypted with a non-exportable AES key held by the
 * Android keystore. The ciphertext lives in app-private preferences. Before
 * any value is decrypted, the app asks for biometrics or the phone's screen
 * lock through {@link BiometricPrompt}. The vault is only offered on Android 9
 * and newer because that is where the platform prompt supports device
 * credentials alongside biometrics.</p>
 */
final class VaultManager {

    private static final String KEY_ALIAS = "ont_router_vault";
    private static final String KEY_VAULT = "vault_blob";
    private static final String KEYSTORE = "AndroidKeyStore";
    private static final String TRANSFORMATION = "AES/GCM/NoPadding";
    private static final int GCM_TAG_BITS = 128;

    private static final int AUTH_BIOMETRIC_WEAK = 0x00FF;
    private static final int AUTH_DEVICE_CREDENTIAL = 0x8000;
    private static final int CREDENTIAL_REQUEST_CODE = 7201;

    private final Activity activity;
    private final SharedPreferences prefs;
    private final WebView webView;
    private final KeyguardManager keyguardManager;

    private String pendingRequestId;
    private Runnable pendingAction;
    private CancellationSignal cancellationSignal;

    VaultManager(Activity activity, WebView webView) {
        this.activity = activity;
        this.prefs = activity.getSharedPreferences(
                RouterBridge.PREFS_NAME, Context.MODE_PRIVATE
        );
        this.webView = webView;
        this.keyguardManager = (KeyguardManager) activity.getSystemService(
                Context.KEYGUARD_SERVICE
        );
    }

    Map<String, Object> status() {
        boolean deviceSecure = keyguardManager != null
                && keyguardManager.isDeviceSecure();
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("available", Build.VERSION.SDK_INT >= Build.VERSION_CODES.P
                && deviceSecure);
        data.put("enrolled", deviceSecure);
        data.put("saved", prefs.contains(KEY_VAULT));
        data.put("label", label());
        return data;
    }

    void save(String requestId, String username, String password) {
        activity.runOnUiThread(() -> saveOnUi(requestId, username, password));
    }

    private void saveOnUi(String requestId, String username, String password) {
        if (!isAvailable()) {
            replyError(requestId,
                    "Biometric unlock needs Android 9 or newer and a screen lock on this phone.");
            return;
        }
        if (username == null || username.trim().isEmpty()
                || password == null || password.isEmpty()) {
            replyError(requestId, "Enter the router username and password.");
            return;
        }
        // The user already authenticated with the router in this session. The
        // Settings switch saves those in-memory credentials without asking for
        // the password a second time.
        try {
            store(username.trim(), password);
            Map<String, Object> data = new LinkedHashMap<>();
            data.put("saved", true);
            data.put("label", label());
            replyOk(requestId, data);
        } catch (Exception exc) {
            replyError(requestId,
                    "The password could not be saved securely. Try again.");
        }
    }

    void unlock(String requestId) {
        activity.runOnUiThread(() -> unlockOnUi(requestId));
    }

    private void unlockOnUi(String requestId) {
        if (!isAvailable()) {
            replyError(requestId,
                    "Biometric unlock needs Android 9 or newer and a screen lock on this phone.");
            return;
        }
        if (!prefs.contains(KEY_VAULT)) {
            replyError(requestId,
                    "No saved router password. Sign in with the router password first.");
            return;
        }
        authenticate(
                requestId,
                "Unlock router password",
                "Use biometrics or your phone PIN to sign in to the router.",
                () -> {
                    try {
                        JSONObject stored = read();
                        Map<String, Object> data = new LinkedHashMap<>();
                        data.put("username", stored.optString("username", ""));
                        data.put("password", stored.optString("password", ""));
                        replyOk(requestId, data);
                    } catch (Exception exc) {
                        prefs.edit().remove(KEY_VAULT).apply();
                        replyError(requestId,
                                "The saved password could not be read. Save it again from Settings.");
                    }
                }
        );
    }

    void authorize(String requestId) {
        activity.runOnUiThread(() -> authorizeOnUi(requestId));
    }

    private void authorizeOnUi(String requestId) {
        if (!isAvailable()) {
            replyError(requestId,
                    "Biometric unlock needs Android 9 or newer and a screen lock on this phone.");
            return;
        }
        authenticate(
                requestId,
                "Unlock Wi-Fi settings",
                "Confirm it's you before showing or changing a Wi-Fi password.",
                () -> {
                    Map<String, Object> data = new LinkedHashMap<>();
                    data.put("authorized", true);
                    replyOk(requestId, data);
                }
        );
    }

    void forget() {
        prefs.edit().remove(KEY_VAULT).apply();
        try {
            KeyStore keyStore = KeyStore.getInstance(KEYSTORE);
            keyStore.load(null);
            if (keyStore.containsAlias(KEY_ALIAS)) {
                keyStore.deleteEntry(KEY_ALIAS);
            }
        } catch (Exception exc) {
            // Removing the ciphertext is enough to make the old value unusable.
        }
    }

    void forgetSilently() {
        prefs.edit().remove(KEY_VAULT).apply();
        try {
            KeyStore keyStore = KeyStore.getInstance(KEYSTORE);
            keyStore.load(null);
            if (keyStore.containsAlias(KEY_ALIAS)) {
                keyStore.deleteEntry(KEY_ALIAS);
            }
        } catch (Exception exc) {
            // Best effort during a router-address change or app-data reset.
        }
    }

    private boolean isAvailable() {
        return Build.VERSION.SDK_INT >= Build.VERSION_CODES.P
                && keyguardManager != null
                && keyguardManager.isDeviceSecure();
    }

    private String label() {
        PackageManager manager = activity.getPackageManager();
        boolean biometrics = manager.hasSystemFeature(PackageManager.FEATURE_FINGERPRINT)
                || manager.hasSystemFeature(PackageManager.FEATURE_FACE)
                || manager.hasSystemFeature(PackageManager.FEATURE_IRIS);
        return biometrics ? "biometrics or your phone PIN" : "your phone PIN";
    }

    private void authenticate(
            String requestId,
            String title,
            String subtitle,
            Runnable action
    ) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.P) {
            replyError(requestId,
                    "Biometric unlock needs Android 9 or newer.");
            return;
        }
        if (pendingRequestId != null) {
            replyError(requestId,
                    "Another secure unlock is already in progress. Finish it first.");
            return;
        }
        if (!biometricsReady()) {
            // Some devices expose no enrolled biometric but still have a
            // working phone PIN/pattern. The platform prompt cannot always
            // start in that state, so use the system credential screen.
            startDeviceCredential(requestId, title, subtitle, action);
            return;
        }
        pendingRequestId = requestId;
        pendingAction = action;

        try {
            BiometricPrompt.Builder builder = new BiometricPrompt.Builder(activity)
                    .setTitle(title)
                    .setSubtitle(subtitle);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                builder.setAllowedAuthenticators(
                        AUTH_BIOMETRIC_WEAK | AUTH_DEVICE_CREDENTIAL
                );
            } else {
                builder.setDeviceCredentialAllowed(true);
            }
            BiometricPrompt prompt = builder.build();
            cancellationSignal = new CancellationSignal();
            prompt.authenticate(
                    cancellationSignal,
                    activity.getMainExecutor(),
                    new BiometricPrompt.AuthenticationCallback() {
                        @Override
                        public void onAuthenticationSucceeded(
                                BiometricPrompt.AuthenticationResult result
                        ) {
                            cancellationSignal = null;
                            Runnable next = pendingAction;
                            pendingAction = null;
                            pendingRequestId = null;
                            if (next != null) next.run();
                        }

                        @Override
                        public void onAuthenticationError(
                                int errorCode,
                                CharSequence errString
                        ) {
                            cancellationSignal = null;
                            if (biometricUnavailable(errorCode)) {
                                pendingAction = null;
                                pendingRequestId = null;
                                startDeviceCredential(
                                        requestId, title, subtitle, action
                                );
                                return;
                            }
                            pendingAction = null;
                            pendingRequestId = null;
                            replyError(requestId, authenticationMessage(
                                    errorCode, errString
                            ));
                        }

                        @Override
                        public void onAuthenticationFailed() {
                            // Keep the prompt open; the platform handles retries.
                        }
                    }
            );
        } catch (Exception | LinkageError exc) {
            cancellationSignal = null;
            pendingAction = null;
            pendingRequestId = null;
            startDeviceCredential(requestId, title, subtitle, action);
        }
    }

    private boolean biometricsReady() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return true;
        try {
            BiometricManager manager = activity.getSystemService(
                    BiometricManager.class
            );
            return manager != null
                    && manager.canAuthenticate(AUTH_BIOMETRIC_WEAK)
                    == BiometricManager.BIOMETRIC_SUCCESS;
        } catch (Exception | LinkageError exc) {
            // A vendor build can throw here when biometrics are unavailable or
            // when the permission check fails. Fall back to the phone PIN
            // instead of taking the app down before the credential screen.
            return false;
        }
    }

    private static boolean biometricUnavailable(int errorCode) {
        return errorCode == BiometricPrompt.BIOMETRIC_ERROR_HW_NOT_PRESENT
                || errorCode == BiometricPrompt.BIOMETRIC_ERROR_HW_UNAVAILABLE
                || errorCode == BiometricPrompt.BIOMETRIC_ERROR_NO_BIOMETRICS
                || errorCode == BiometricManager.BIOMETRIC_ERROR_NONE_ENROLLED;
    }

    private void startDeviceCredential(
            String requestId,
            String title,
            String subtitle,
            Runnable action
    ) {
        if (keyguardManager == null || !keyguardManager.isDeviceSecure()) {
            replyError(requestId,
                    "Set a phone PIN, pattern, or password before using biometric unlock.");
            return;
        }
        Intent intent;
        try {
            intent = keyguardManager.createConfirmDeviceCredentialIntent(
                    title, subtitle
            );
        } catch (Exception | LinkageError exc) {
            intent = null;
        }
        if (intent == null) {
            replyError(requestId,
                    "The phone's secure unlock screen is not available. Try again.");
            return;
        }
        pendingRequestId = requestId;
        pendingAction = action;
        try {
            activity.startActivityForResult(intent, CREDENTIAL_REQUEST_CODE);
        } catch (Exception | LinkageError exc) {
            pendingRequestId = null;
            pendingAction = null;
            replyError(requestId,
                    "The phone's secure unlock screen could not start. Try again.");
        }
    }

    void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode != CREDENTIAL_REQUEST_CODE) return;
        Runnable next = pendingAction;
        String requestId = pendingRequestId;
        pendingAction = null;
        pendingRequestId = null;
        if (resultCode == Activity.RESULT_OK) {
            if (next != null) next.run();
            return;
        }
        if (requestId != null) replyError(requestId, "Unlock canceled.");
    }

    private static String authenticationMessage(
            int errorCode,
            CharSequence errString
    ) {
        if (errorCode == BiometricPrompt.BIOMETRIC_ERROR_USER_CANCELED
                || errorCode == BiometricPrompt.BIOMETRIC_ERROR_CANCELED) {
            return "Unlock canceled.";
        }
        if (errorCode == BiometricPrompt.BIOMETRIC_ERROR_LOCKOUT
                || errorCode == BiometricPrompt.BIOMETRIC_ERROR_LOCKOUT_PERMANENT) {
            return "Too many attempts. Wait a moment, then try again.";
        }
        if (errString != null && errString.length() > 0) {
            return errString.toString();
        }
        return "The secure unlock did not complete.";
    }

    private void store(String username, String password) throws Exception {
        JSONObject payload = new JSONObject();
        payload.put("username", username);
        payload.put("password", password);

        Cipher cipher = Cipher.getInstance(TRANSFORMATION);
        cipher.init(Cipher.ENCRYPT_MODE, secretKey());
        byte[] iv = cipher.getIV();
        byte[] ciphertext = cipher.doFinal(
                payload.toString().getBytes(StandardCharsets.UTF_8)
        );
        String blob = Base64.encodeToString(iv, Base64.NO_WRAP)
                + ":"
                + Base64.encodeToString(ciphertext, Base64.NO_WRAP);
        prefs.edit().putString(KEY_VAULT, blob).apply();
    }

    private JSONObject read() throws Exception {
        String blob = prefs.getString(KEY_VAULT, "");
        if (blob == null || blob.isEmpty()) {
            throw new IllegalStateException("No vault");
        }
        String[] parts = blob.split(":", 2);
        if (parts.length != 2) {
            throw new IllegalStateException("Invalid vault");
        }
        byte[] iv = Base64.decode(parts[0], Base64.NO_WRAP);
        byte[] ciphertext = Base64.decode(parts[1], Base64.NO_WRAP);

        Cipher cipher = Cipher.getInstance(TRANSFORMATION);
        cipher.init(
                Cipher.DECRYPT_MODE,
                secretKey(),
                new GCMParameterSpec(GCM_TAG_BITS, iv)
        );
        byte[] plaintext = cipher.doFinal(ciphertext);
        return new JSONObject(new String(plaintext, StandardCharsets.UTF_8));
    }

    private SecretKey secretKey() throws Exception {
        KeyStore keyStore = KeyStore.getInstance(KEYSTORE);
        keyStore.load(null);
        if (!keyStore.containsAlias(KEY_ALIAS)) {
            KeyGenerator generator = KeyGenerator.getInstance(
                    KeyProperties.KEY_ALGORITHM_AES, KEYSTORE
            );
            KeyGenParameterSpec spec = new KeyGenParameterSpec.Builder(
                    KEY_ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT
            )
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .build();
            generator.init(spec);
            generator.generateKey();
        }
        return (SecretKey) keyStore.getKey(KEY_ALIAS, null);
    }

    private void replyOk(String requestId, Map<String, Object> data) {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("ok", true);
        payload.put("data", data);
        reply(requestId, payload);
    }

    private void replyError(String requestId, String message) {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("ok", false);
        payload.put("error", message);
        payload.put("code", "vault_error");
        reply(requestId, payload);
    }

    private void reply(String requestId, Map<String, Object> payload) {
        if (webView == null) return;
        String script = "window.__ontVaultResult("
                + Json.stringify(requestId == null ? "" : requestId)
                + ","
                + Json.stringify(payload)
                + ")";
        webView.post(() -> webView.evaluateJavascript(script, null));
    }
}
