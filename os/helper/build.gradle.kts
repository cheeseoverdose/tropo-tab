plugins {
    id("com.android.application")
}

// Tropo OS's helper (see its manifest). Signed with the same key as Tropo Tab: only so does it listen to it
android {
    namespace = "tropo.os"
    compileSdk = 35
    defaultConfig {
        applicationId = "io.github.cheeseoverdose.tropoos"
        minSdk = 30
        targetSdk = 35
        versionCode = 1
        versionName = "1"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_1_8
        targetCompatibility = JavaVersion.VERSION_1_8
    }
    lint {
        checkReleaseBuilds = false
        textReport = true
        // (It is one of the system's programs: that is what it is for)
        disable += "ProtectedPermissions"
    }
    val key = System.getenv("TAB_KEYSTORE")
    if (key != null) {
        signingConfigs.create("tab") {
            storeFile = file(key)
            storePassword = System.getenv("TAB_KEYSTORE_PASSWORD")
            keyAlias = "tropo-tab"
            keyPassword = System.getenv("TAB_KEYSTORE_PASSWORD")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName(if (key != null) "tab" else "debug")
        }
    }
}
