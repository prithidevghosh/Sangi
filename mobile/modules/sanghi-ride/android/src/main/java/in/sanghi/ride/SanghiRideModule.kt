package `in`.sanghi.ride

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Typeface
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import com.facebook.react.common.assets.ReactFontManager
import expo.modules.kotlin.AppContext
import expo.modules.kotlin.exception.Exceptions
import expo.modules.kotlin.functions.Queues
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import expo.modules.kotlin.views.ExpoView

class SanghiRouteView(context: Context, appContext: AppContext) : ExpoView(context, appContext) {
    init { addView(RoutePrint(context), LayoutParams(MATCH_PARENT, MATCH_PARENT)) }
}

class SanghiRideModule : Module() {
    private val context get() = appContext.reactContext ?: throw Exceptions.ReactContextLost()

    override fun definition() = ModuleDefinition {
        Name("SanghiRide")

        OnCreate {
            val font = Typeface.createFromAsset(context.assets, "type/InstrumentSerif-Regular.ttf")
            ReactFontManager.getInstance().setTypeface("SanghiSerif", Typeface.NORMAL, font)
        }

        View(SanghiRouteView::class) {}

        AsyncFunction("status") {
            val voice = Voice.active
            mapOf(
                "keySaved" to context.getSharedPreferences("vault", 0).contains("value"),
                "accessEnabled" to (RideAccess.current != null),
                "listening" to (voice != null),
                "caption" to (voice?.caption ?: ""),
                "detail" to context.getSharedPreferences("ride", 0)
                    .getString("message", "Say an address or a landmark. I’ll read out Uber’s matches.")
            )
        }.runOnQueue(Queues.MAIN)

        AsyncFunction("openControls") { accessibility: Boolean ->
            val activity = appContext.currentActivity ?: throw Exceptions.MissingActivity()
            activity.startActivity(Intent(activity, Home::class.java).setAction(
                if (accessibility) Home.OPEN_ACCESS else Home.OPEN_SETTINGS
            ))
        }.runOnQueue(Queues.MAIN)

        AsyncFunction("startVoice") {
            val activity = appContext.currentActivity ?: throw Exceptions.MissingActivity()
            check(context.getSharedPreferences("vault", 0).contains("value")) { "Add your Gemini key in Settings." }
            check(RideAccess.current != null) { "Enable ride assistance in Android Settings." }
            check(activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                "Microphone access is needed to hear your request."
            }
            if (Voice.active == null) activity.startForegroundService(Intent(activity, Voice::class.java))
        }.runOnQueue(Queues.MAIN)

        AsyncFunction("endVoice") {
            context.stopService(Intent(context, Voice::class.java))
        }.runOnQueue(Queues.MAIN)
    }
}
