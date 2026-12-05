package in.sanghi.ride;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.security.KeyStore;
import javax.crypto.*;

final class Vault {
  private static final String NAME = "sanghi.personal.gemini";

  private static SecretKey key() throws Exception {
    KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
    ks.load(null);
    if (ks.containsAlias(NAME)) return (SecretKey) ks.getKey(NAME, null);
    KeyGenerator gen = KeyGenerator.getInstance("AES", "AndroidKeyStore");
    gen.init(
        new KeyGenParameterSpec.Builder(
                NAME, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .build());
    return gen.generateKey();
  }

  static void save(Context c, String value) throws Exception {
    var prefs = c.getSharedPreferences("vault", 0);
    if (value.isEmpty()) {
      prefs.edit().clear().apply();
      return;
    }
    Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(Cipher.ENCRYPT_MODE, key());
    prefs
        .edit()
        .putString("iv", b64(cipher.getIV()))
        .putString("value", b64(cipher.doFinal(value.getBytes("UTF-8"))))
        .apply();
  }

  static String read(Context c) {
    var prefs = c.getSharedPreferences("vault", 0);
    try {
      if (!prefs.contains("value")) return "";
      Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
      cipher.init(
          Cipher.DECRYPT_MODE,
          key(),
          new javax.crypto.spec.GCMParameterSpec(128, Base64.decode(prefs.getString("iv", ""), 0)));
      return new String(cipher.doFinal(Base64.decode(prefs.getString("value", ""), 0)), "UTF-8");
    } catch (Exception e) {
      return "";
    }
  }

  private static String b64(byte[] v) {
    return Base64.encodeToString(v, Base64.NO_WRAP);
  }
}
