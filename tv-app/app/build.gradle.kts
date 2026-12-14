plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

android {
    namespace = "app.anjtv.tv"
    compileSdk {
        // Compose 1.13 needs API 37.1 to compile against; targetSdk stays 36 (runtime behaviour).
        version = release(37) {
            minorApiLevel = 1
        }
    }

    defaultConfig {
        applicationId = "app.anjtv.tv"
        minSdk = 29 // Android 10: the oldest Google TV / Android TV release the app supports
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
        // The anjtv server Setup fills in (REQ-016): gradle.properties, or -Panjtv.defaultBackendUrl=...
        val defaultBackendUrl = providers.gradleProperty("anjtv.defaultBackendUrl").get()
        buildConfigField("String", "DEFAULT_BACKEND_URL", "\"$defaultBackendUrl\"")
        // Google TV / Android TV boxes are ARM; the FFmpeg audio decoder (REQ-030) ships for these only.
        ndk {
            abiFilters += listOf("arm64-v8a", "armeabi-v7a")
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.compose.foundation)
    implementation(libs.compose.ui)
    implementation(libs.tv.material)
    implementation(libs.datastore.preferences)
    implementation(libs.retrofit)
    implementation(libs.retrofit.kotlinx.serialization)
    implementation(libs.okhttp)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.media3.exoplayer)
    implementation(libs.media3.ui)
    implementation(libs.media3.okhttp)
    // Media3's FFmpeg audio decoder (AC3, E-AC3, DTS) for boxes without their own; not on Maven,
    // so built by scripts/build-ffmpeg-decoder.sh (SPEC-002, REQ-030). See libs/README.md.
    implementation(files("../libs/media3-decoder-ffmpeg-${libs.versions.media3.get()}.aar"))
    implementation(libs.media3.decoder)
    testImplementation(libs.junit)
    testImplementation(libs.okhttp.mockwebserver)
}
