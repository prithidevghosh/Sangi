package in.sanghi.ride;

import android.util.Base64;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.security.KeyStore;
import java.security.cert.CertificateFactory;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.*;
import okhttp3.*;
import org.json.JSONObject;

final class Backend {
  static final OkHttpClient http = client();
  // Family writes use single-use invitations or stable event IDs. Recover stale
  // pooled connections without changing the retry policy for ride actions.
  private static final OkHttpClient journal = http.newBuilder().retryOnConnectionFailure(true).build();

  private static OkHttpClient client() {
    var builder =
        new OkHttpClient.Builder()
            .followRedirects(false)
            .followSslRedirects(false)
            .retryOnConnectionFailure(false)
            .pingInterval(20, TimeUnit.SECONDS);
    if (!BuildConfig.API_CERT.isEmpty()) {
      try {
        var ca =
            CertificateFactory.getInstance("X.509")
                .generateCertificate(
                    new ByteArrayInputStream(Base64.decode(BuildConfig.API_CERT, Base64.DEFAULT)));
        var store = KeyStore.getInstance(KeyStore.getDefaultType());
        store.load(null);
        store.setCertificateEntry("sanghi", ca);
        var trust = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
        trust.init(store);
        var manager = (X509TrustManager) trust.getTrustManagers()[0];
        var tls = SSLContext.getInstance("TLS");
        tls.init(null, new TrustManager[] {manager}, null);
        builder.sslSocketFactory(tls.getSocketFactory(), manager);
      } catch (Exception e) {
        throw new IllegalStateException("Invalid backend TLS configuration", e);
      }
    }
    return builder.build();
  }

  private static volatile String installationToken;

  static synchronized void configureInstallation() throws Exception {
    if (!BuildConfig.DEVICE_CREDENTIAL.isEmpty() || installationToken != null) return;
    String alias = "sangi-pilot-v1";
    var store = KeyStore.getInstance("AndroidKeyStore");
    store.load(null);
    if (!store.containsAlias(alias)) {
      var generator = javax.crypto.KeyGenerator.getInstance("HmacSHA256", "AndroidKeyStore");
      generator.init(new android.security.keystore.KeyGenParameterSpec.Builder(alias,
          android.security.keystore.KeyProperties.PURPOSE_SIGN).build());
      generator.generateKey();
    }
    var mac = javax.crypto.Mac.getInstance("HmacSHA256");
    mac.init(store.getKey(alias, null));
    installationToken = Base64.encodeToString(mac.doFinal(BuildConfig.API_ORIGIN.getBytes(
        java.nio.charset.StandardCharsets.UTF_8)), Base64.NO_PADDING | Base64.NO_WRAP | Base64.URL_SAFE);
  }

  static final class ResponseError extends IOException {
    final int status;
    ResponseError(int status, String message) { super(message); this.status = status; }
  }

  static JSONObject request(String method, String path, JSONObject data) throws Exception {
    configureInstallation();
    String origin = path.startsWith("/v1/family/") && !BuildConfig.FAMILY_ORIGIN.isEmpty()
        ? BuildConfig.FAMILY_ORIGIN : BuildConfig.API_ORIGIN;
    var b =
        new Request.Builder()
            .url(origin + path)
            .header("Authorization", "Bearer " + (installationToken != null ? installationToken : BuildConfig.DEVICE_CREDENTIAL));
    var body =
        data == null
            ? null
            : RequestBody.create(MediaType.get("application/json"), data.toString());
    var transport = path.startsWith("/v1/family/") ? journal : http;
    try (var r = transport.newCall(b.method(method, body).build()).execute()) {
      if (!r.isSuccessful()) {
        String message =
            switch (r.code()) {
              case 503 -> "Sangi’s voice service isn’t configured yet. Contact the project owner.";
              case 401 -> "This build needs to be paired with the Sangi backend.";
              case 403 -> "This invitation is invalid or has already been used.";
              case 409 ->
                  "Another session or booking decision is still active. Check Uber and try again.";
              default -> "Sangi’s server returned HTTP " + r.code() + ".";
            };
        throw new ResponseError(r.code(), message);
      }
      return r.code() == 204 ? new JSONObject() : new JSONObject(r.body().string());
    }
  }
}
