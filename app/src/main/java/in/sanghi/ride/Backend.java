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

  static JSONObject request(String method, String path, JSONObject data) throws Exception {
    var b =
        new Request.Builder()
            .url(BuildConfig.API_ORIGIN + path)
            .header("Authorization", "Bearer " + BuildConfig.DEVICE_CREDENTIAL);
    var body =
        data == null
            ? null
            : RequestBody.create(MediaType.get("application/json"), data.toString());
    try (var r = http.newCall(b.method(method, body).build()).execute()) {
      if (!r.isSuccessful()) {
        String message =
            switch (r.code()) {
              case 503 -> "Sanghi’s voice service isn’t configured yet. Contact the project owner.";
              case 401 -> "This build needs to be paired with the Sanghi backend.";
              case 409 ->
                  "Another session or booking decision is still active. Check Uber and try again.";
              default -> "Sanghi’s server returned HTTP " + r.code() + ".";
            };
        throw new IOException(message);
      }
      return r.code() == 204 ? new JSONObject() : new JSONObject(r.body().string());
    }
  }
}
