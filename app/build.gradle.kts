import javax.inject.Inject

plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

// ./gradlew :app:assembleRelease                       the tablet's: 32-bit and 64-bit ARM
// ./gradlew :app:assembleDebug -Pabis=x86_64           an emulator's
// ./gradlew :helper:assembleRelease                    Tropo OS's small helper (os/)
val abis = ((findProperty("abis") as String?) ?: "armeabi-v7a,arm64-v8a").split(",")
val code = (System.getenv("TAB_CODE") ?: "1").toInt()
val buildPy = (findProperty("python") as String?) ?: "python3.11"
val third = rootProject.file("third_party")

android {
    namespace = "tropo.tab"
    compileSdk = 35

    defaultConfig {
        applicationId = "io.github.cheeseoverdose.tropotab"
        minSdk = 24
        // Android 9's rules: the tablet's own, and those that let the app read the memory card's folders as files
        targetSdk = 28
        versionCode = code
        versionName = "1.$code"
        ndk { abiFilters += abis }
        externalNativeBuild { cmake { targets += "tropotab" } }
    }
    externalNativeBuild { cmake { path = file("src/main/cpp/CMakeLists.txt") } }

    sourceSets.getByName("main") {
        java.srcDirs("src/main/java", "src/main/usb", File(third, "usb-serial-for-android/usbSerialForAndroid/src/main/java"))
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_1_8
        targetCompatibility = JavaVersion.VERSION_1_8
    }
    androidResources { noCompress += listOf("zip", "twd", "topo", "wav", "lean") }  // (the topo map's detail, the sounds and how gravity leans are read where they lie: tropotab/detail.py, Sfx.java, tropotab/lean.py)
    packaging { jniLibs { useLegacyPackaging = true } }        // (ctypes opens the C library as a file)
    lint {
        // Not for the Play Store: its wishes about newer Androids don't hold here. What does is checked by :app:lintRelease
        disable += listOf("ExpiredTargetSdkVersion", "OldTargetApi")
        // (What needs a permission is asked about before: Ble.trouble(), Tablet.may())
        disable += "MissingPermission"
        checkReleaseBuilds = false
        textReport = true
    }

    // The releases' own key, where the workflow has it (.github/workflows/build.yml); without it the debug key, and then
    // Android won't take the app as an update of a released one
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
        debug {
            // (Tropo OS knows the app by its own name: -Pplain, for trying that)
            if (findProperty("plain") == null) applicationIdSuffix = ".debug"
        }
    }
}

chaquopy {
    defaultConfig {
        version = "3.11"        // the newest that Chaquopy has for 32-bit ARM, which this tablet's Android most likely is
        buildPython(buildPy)
        pip {
            options("--no-deps")
            install("-r", rootProject.file("requirements.txt").path)
            install("-r", rootProject.file("requirements-android.txt").path)
        }
    }
}

dependencies {
    implementation("androidx.annotation:annotation:1.9.1")
}

// Tropo Pi's programs and pages into the app as one zip
abstract class PackPi : DefaultTask() {
    @get:InputFiles
    @get:PathSensitive(PathSensitivity.RELATIVE)
    abstract val from: ConfigurableFileCollection

    @get:InputFile
    @get:PathSensitive(PathSensitivity.NONE)
    abstract val script: RegularFileProperty

    @get:Input
    abstract val python: Property<String>

    @get:OutputDirectory
    abstract val out: DirectoryProperty

    @get:Inject
    abstract val exec: ExecOperations

    @TaskAction
    fun pack() {
        exec.exec { commandLine(python.get(), script.get().asFile.path, out.get().file("pi.zip").asFile.path) }
    }
}

val packPi = tasks.register<PackPi>("packPi") {
    from.from(rootProject.fileTree("tropo-pi/pi") { exclude("**/__pycache__/**") })
    script.set(rootProject.file("tools/pack_pi.py"))
    python.set(buildPy)
}
androidComponents {
    onVariants { v -> v.sources.assets?.addGeneratedSourceDirectory(packPi, PackPi::out) }
}
