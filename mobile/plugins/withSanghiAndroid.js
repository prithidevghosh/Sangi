// Keep native builds reproducible when Expo regenerates its Android project.
const { withAppBuildGradle, withProjectBuildGradle } = require('expo/config-plugins');

module.exports = function withSanghiAndroid(config) {
  config = withProjectBuildGradle(config, mod => {
    const override = 'rootProject.ext.ndkVersion = "28.2.13676358"';
    if (!mod.modResults.contents.includes(override)) mod.modResults.contents += '\n' + override + '\n';
    return mod;
  });
  return withAppBuildGradle(config, mod => {
    const pilot = "android.buildTypes.release.applicationIdSuffix = '.pilot'";
    if (!mod.modResults.contents.includes(pilot)) mod.modResults.contents += '\n' + pilot + '\n';
    if (mod.modResults.contents.includes('// Sanghi test build')) return mod;
    mod.modResults.contents += `
// Sanghi test build is an isolated client that can only use the ride fixture.
react { debuggableVariants = ["debug", "rideQa"] }
android {
    defaultConfig { ndk { abiFilters(*(project.findProperty("reactNativeArchitectures") ?: "arm64-v8a,armeabi-v7a,x86,x86_64").split(",")) } }
    buildTypes {
        rideQa {
            initWith debug
            applicationIdSuffix '.qa'
            matchingFallbacks = ['debug']
        }
    }
    sourceSets.rideQa.manifest.srcFile('src/debug/AndroidManifest.xml')
}
`;
    return mod;
  });
};
