// The cross-vendor GPU spike's LiteRT runner (bench/xgpu/run_phone_litert.sh): an app with no activity whose
// instrumentation test runs v3's encoder (.tflite, bench/xgpu/litert.py) with LiteRT's CompiledModel API.
// An app rather than a binary: LiteRT's GPU accelerator needs the vendor OpenCL library, which only an app can
// declare (<uses-native-library>). After zimage-phone's bench/litert-app (5447825), without the NPU.
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val litertVersion = "2.3.0"

android {
    namespace = "dev.chakib.wbxgpu"
    compileSdk = 36

    defaultConfig {
        applicationId = "dev.chakib.wbxgpu"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        ndk {
            abiFilters += "arm64-v8a"
        }
    }

    sourceSets {
        getByName("androidTest").java.srcDir("src/androidTest/kotlin")
    }

    packaging {
        // Extract the .so files so LiteRT can dlopen its GPU accelerator (libLiteRtClGlAccelerator.so) by name.
        jniLibs.useLegacyPackaging = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    // LiteRT 2.x (Apache-2.0): CompiledModel API and the ML Drift OpenCL/OpenGL GPU accelerator.
    implementation("com.google.ai.edge.litert:litert:$litertVersion")
    implementation("com.google.ai.edge.litert:litert-gpu:$litertVersion")

    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
    androidTestImplementation("junit:junit:4.13.2")
}
