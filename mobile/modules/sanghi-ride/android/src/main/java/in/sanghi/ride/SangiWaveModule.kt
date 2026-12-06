package `in`.sanghi.ride

import android.content.Context
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import expo.modules.kotlin.AppContext
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import expo.modules.kotlin.views.ExpoView

class SangiWave(context: Context, appContext: AppContext) : ExpoView(context, appContext) {
    init { addView(VoiceWaveView(context), LayoutParams(MATCH_PARENT, MATCH_PARENT)) }
}

class SangiWaveModule : Module() {
    override fun definition() = ModuleDefinition {
        Name("SangiWave")
        View(SangiWave::class) {}
    }
}
