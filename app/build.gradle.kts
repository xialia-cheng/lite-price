import java.util.Properties

plugins {
  alias(libs.plugins.android.application)
  alias(libs.plugins.kotlin.compose)
  alias(libs.plugins.kotlin.serialization)
  alias(libs.plugins.secrets)
}

android {
  namespace = "com.example"
  compileSdk { version = release(36) { minorApiLevel = 1 } }

  defaultConfig {
    applicationId = "com.xialia.liteprice"
    minSdk = 26
    targetSdk = 35
    versionCode = System.getenv("RELEASE_VERSION_CODE")?.toInt() ?: 1
    versionName = System.getenv("RELEASE_VERSION_NAME") ?: "1.0.0"

    testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
  }

  val localSigning = Properties().apply {
    val config = rootProject.file("keystore.properties")
    if (config.isFile) config.inputStream().use { load(it) }
  }
  fun signingValue(name: String, property: String): String? =
    System.getenv(name)?.takeIf { it.isNotBlank() }
      ?: (localSigning.getProperty(name) ?: localSigning.getProperty(property))?.takeIf { it.isNotBlank() }

  val releasePath = signingValue("KEYSTORE_PATH", "storeFile")
  val storeSecret = signingValue("STORE_PASSWORD", "storePassword")
  val keySecret = signingValue("KEY_PASSWORD", "keyPassword")
  val useReleaseKey = listOf(releasePath, storeSecret, keySecret).any { it != null }
  val localDebugKey = rootProject.file("debug.keystore")
  signingConfigs {
    create("debugConfig") {
      initWith(signingConfigs.getByName("debug"))
      if (localDebugKey.isFile) storeFile = localDebugKey
    }
    create("release") {
      if (useReleaseKey) {
        require(releasePath != null && storeSecret != null && keySecret != null) {
          "Incomplete release signing configuration"
        }
        storeFile = rootProject.file(releasePath)
        storePassword = storeSecret
        keyAlias = signingValue("KEY_ALIAS", "keyAlias") ?: "liteprice"
        keyPassword = keySecret
      }
    }
  }

  // Only the built-in debug config creates a missing keystore on fresh runners.
  val debugSigning = signingConfigs.getByName(if (localDebugKey.isFile) "debugConfig" else "debug")
  buildTypes {
    release {
      isCrunchPngs = false
      isMinifyEnabled = false
      proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
      signingConfig = if (useReleaseKey) signingConfigs.getByName("release") else debugSigning
    }
    debug {
      signingConfig = debugSigning
    }
  }
  compileOptions {
    sourceCompatibility = JavaVersion.VERSION_11
    targetCompatibility = JavaVersion.VERSION_11
  }
  buildFeatures {
    compose = true
    buildConfig = true
  }
  testOptions { unitTests { isIncludeAndroidResources = true } }
  dependenciesInfo {
    includeInApk = false
    includeInBundle = true
  }
}

// Configure the Secrets Gradle Plugin to use .env and .env.example files
// to match the convention used in Web projects.
secrets {
  propertiesFileName = ".env"
  defaultPropertiesFileName = ".env.example"
  ignoreList.add("FIREBASE_APPCHECK_DEBUG_TOKEN")
}

// Some unused dependencies are commented out below instead of being removed.
// This makes it easy to add them back in the future if needed.
dependencies {
  implementation(platform(libs.androidx.compose.bom))
  // implementation(libs.accompanist.permissions)
  implementation(libs.androidx.activity.compose)
  // implementation(libs.androidx.camera.camera2)
  // implementation(libs.androidx.camera.core)
  // implementation(libs.androidx.camera.lifecycle)
  // implementation(libs.androidx.camera.view)
  implementation(libs.androidx.compose.material.icons.core)
  implementation(libs.androidx.compose.material.icons.extended)
  implementation(libs.androidx.compose.material3)
  implementation(libs.androidx.compose.ui)
  implementation(libs.androidx.compose.ui.graphics)
  implementation(libs.androidx.compose.ui.tooling.preview)
  implementation(libs.androidx.core.ktx)
  // implementation(libs.androidx.datastore.preferences)
  implementation(libs.androidx.lifecycle.runtime.compose)
  implementation(libs.androidx.lifecycle.runtime.ktx)
  implementation(libs.androidx.lifecycle.viewmodel.compose)
  implementation(libs.androidx.navigation.compose)
  // implementation(libs.androidx.room.ktx)
  // implementation(libs.androidx.room.runtime)
  // implementation(libs.coil.compose)
  implementation(libs.kotlinx.coroutines.android)
  implementation(libs.kotlinx.coroutines.core)
  implementation(libs.kotlinx.serialization.json)
  implementation(libs.haze)
  // implementation(libs.play.services.location)
  testImplementation(libs.androidx.compose.ui.test.junit4)
  testImplementation(libs.androidx.core)
  testImplementation(libs.androidx.junit)
  testImplementation(libs.junit)
  testImplementation(libs.kotlinx.coroutines.test)
  testImplementation(libs.robolectric)
  androidTestImplementation(platform(libs.androidx.compose.bom))
  androidTestImplementation(libs.androidx.compose.ui.test.junit4)
  androidTestImplementation(libs.androidx.espresso.core)
  androidTestImplementation(libs.androidx.junit)
  androidTestImplementation(libs.androidx.runner)
  debugImplementation(libs.androidx.compose.ui.test.manifest)
  debugImplementation(libs.androidx.compose.ui.tooling)
}
