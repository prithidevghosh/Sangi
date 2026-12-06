package in.sanghi.fixture;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import java.util.ArrayList;
import java.util.List;

/** Returns the same shape of result as the system voice input dialog on a phone. */
public class SpeechFixture extends Activity {
  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    setResult(RESULT_OK, new Intent().putStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS,
        new ArrayList<>(List.of("Is this message a scam?"))));
    finish();
  }
}
