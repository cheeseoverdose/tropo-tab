pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "tropo-tab"
include(":app")
// Tropo OS's own small program (os/README.md)
include(":helper")
project(":helper").projectDir = file("os/helper")
