package in.sanghi.ride;

import android.app.role.RoleManager;
import android.content.Context;
import android.content.SharedPreferences;
import android.media.AudioManager;
import android.os.Build;
import org.json.JSONObject;

public final class CallProtection {
  private static SharedPreferences store(Context c) {
    return c.getSharedPreferences("sangi_call_check", Context.MODE_PRIVATE);
  }

  public static boolean inCall(Context c) {
    AudioManager audio = c.getSystemService(AudioManager.class);
    if (audio == null) return false;
    int mode = audio.getMode();
    return mode == AudioManager.MODE_RINGTONE || mode == AudioManager.MODE_IN_CALL
        || mode == AudioManager.MODE_IN_COMMUNICATION
        || (Build.VERSION.SDK_INT >= 30 && mode == AudioManager.MODE_CALL_SCREENING)
        || (Build.VERSION.SDK_INT >= 33 && (mode == AudioManager.MODE_CALL_REDIRECT || mode == AudioManager.MODE_COMMUNICATION_REDIRECT));
  }

  enum RideCheck { READY, ACTIVE_CALL, REVIEW_AGAIN }

  static String warningAtReview(Context c) {
    return store(c).getString("warningEvent", "");
  }

  static RideCheck rideCheck(boolean activeCall, String reviewed, String current) {
    if (activeCall) return RideCheck.ACTIVE_CALL;
    return !current.isEmpty() && !current.equals(reviewed) ? RideCheck.REVIEW_AGAIN : RideCheck.READY;
  }

  static RideCheck rideCheck(Context c, String reviewed) {
    return rideCheck(inCall(c), reviewed, warningAtReview(c));
  }

  static boolean roleHeld(Context c) {
    if (Build.VERSION.SDK_INT < 29) return false;
    RoleManager roles = c.getSystemService(RoleManager.class);
    return roles != null && roles.isRoleAvailable(RoleManager.ROLE_CALL_SCREENING)
        && roles.isRoleHeld(RoleManager.ROLE_CALL_SCREENING);
  }

  static void observe(Context c, String carrier) {
    SharedPreferences.Editor edit = store(c).edit().putString("carrier", carrier)
        .putLong("screenedAt", System.currentTimeMillis()).remove("report");
    rememberWarning(c, edit, CallRisk.assess(carrier, ""));
    edit.apply();
  }

  static void report(Context c, String request) {
    SharedPreferences prefs = store(c);
    CallRisk.Finding result = CallRisk.assess(prefs.getString("carrier", ""), request);
    SharedPreferences.Editor edit = prefs.edit().putString("report", request)
        .putLong("reportedAt", System.currentTimeMillis());
    rememberWarning(c, edit, result);
    edit.apply();
  }

  private static void rememberWarning(Context c, SharedPreferences.Editor edit, CallRisk.Finding result) {
    if (result.level().equals("no_signal")) return;
    // The saved advice and an interruption of this particular approval are separate facts.
    edit.putString("warningEvent", java.util.UUID.randomUUID().toString());
    if (store(c).getString("holdLevel", "").equals("high") && !result.level().equals("high")) return;
    edit.putBoolean("hold", true).putString("holdLevel", result.level())
        .putString("holdReason", result.reason()).putString("holdAdvice", result.advice());
  }

  static boolean clearAfterCall(Context c) {
    if (inCall(c)) return false;
    store(c).edit().clear().apply();
    return true;
  }

  /** A spoken description is advisory. Only a person's direct touch report can change the hold. */
  public static JSONObject assessDescription(Context c, String request) {
    if (request == null || request.isEmpty()) return latest(c);
    boolean supported = switch (request) {
      case "share_code", "remote_access", "threatened_payment", "money_lost", "payment", "otp_notice" -> true;
      default -> false;
    };
    if (!supported) {
      return RideFlow.json("ok", false, "state", "unknown_call_description",
          "message", "Ask what the caller requested without collecting the code, account or caller number.");
    }
    CallRisk.Finding risk = CallRisk.assess("", request);
    String conditional = switch (request) {
      case "share_code" -> "If the caller asked you to share an OTP or PIN, that is a strong scam warning.";
      case "remote_access" -> "If the caller asked to see or control your screen, that is a strong scam warning.";
      case "threatened_payment" -> "If the caller demanded money to avoid arrest or disconnection, that is a strong scam warning.";
      case "money_lost" -> "If money has already left your account, act promptly.";
      case "payment" -> "If the caller asked for money, check the request independently.";
      default -> "An incoming verification code alone cannot establish fraud.";
    };
    return RideFlow.json("ok", true, "state", "call_guidance", "source", "voice_interpretation",
        "level", risk.level(), "reason", conditional, "guidance", risk.advice(),
        "interpretedRequest", request, "paymentHold", inCall(c), "callAudioCaptured", false);
  }

  public static JSONObject latest(Context c) {
    SharedPreferences p = store(c);
    String carrier = p.getString("carrier", ""), report = p.getString("report", "");
    CallRisk.Finding risk = CallRisk.assess(carrier, report);
    boolean unresolved = p.getBoolean("hold", false);
    if (unresolved && (risk.level().equals("no_signal")
        || (p.getString("holdLevel", "").equals("high") && !risk.level().equals("high")))) {
      risk = new CallRisk.Finding(p.getString("holdLevel", "caution"),
          "An earlier warning is still open. " + p.getString("holdReason", ""),
          p.getString("holdAdvice", "Verify independently before paying."));
    }
    boolean active = inCall(c);
    boolean observed = p.contains("screenedAt") || p.contains("report");
    return RideFlow.json("ok", true, "state", observed ? "call_assessed" : "no_call_evidence",
        "level", risk.level(), "reason", risk.reason(), "guidance", risk.advice(),
        "screenedAt", p.getLong("screenedAt", 0), "reportedAt", p.getLong("reportedAt", 0),
        "paymentHold", active, "warningOpen", unresolved, "activeCall", active, "carrierSignal", carrier,
        "instruction", active ? "The phone is in call mode. Do not request a ride during a call."
            : "Describe saved warnings as past observations. They do not block a new ride. Never claim fraud was proved.",
        "userReported", report, "callAudioCaptured", false);
  }

  private CallProtection() {}
}
