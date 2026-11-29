pluginManagement {
    repositories {
        google()
        // Google-hosted Maven Central mirror first (resilient when repo.maven.apache.org is flaky)
        maven("https://maven-central.storage-download.googleapis.com/maven2/")
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        // Google-hosted Maven Central mirror first (resilient when repo.maven.apache.org is flaky)
        maven("https://maven-central.storage-download.googleapis.com/maven2/")
        mavenCentral()
    }
}
rootProject.name = "SightlineTerminal"
include(":app")
