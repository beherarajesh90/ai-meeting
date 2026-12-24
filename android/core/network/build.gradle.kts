plugins {
    alias(libs.plugins.android.library)
    alias(libs.plugins.serialization)
    alias(libs.plugins.openapi.generator)
}

val openApiOutputDir = layout.buildDirectory.dir("generated/openapi")

openApiGenerate {
    generatorName.set("kotlin")
    inputSpec.set(
        rootProject.layout.projectDirectory
            .file("../contracts/openapi.yaml")
            .asFile
            .absolutePath,
    )
    outputDir.set(openApiOutputDir)
    apiPackage.set("com.quorum.common.network.generated.api")
    modelPackage.set("com.quorum.common.network.generated.model")
    packageName.set("com.quorum.common.network.generated")
    generateApiTests.set(false)
    generateModelTests.set(false)
    generateApiDocumentation.set(false)
    generateModelDocumentation.set(false)
    typeMappings.set(
        mapOf(
            "AnyType" to "JsonElement",
            "UUID" to "kotlin.String",
        ),
    )
    importMappings.set(
        mapOf(
            "JsonElement" to "kotlinx.serialization.json.JsonElement",
        ),
    )
    configOptions.set(
        mapOf(
            "library" to "jvm-retrofit2",
            "serializationLibrary" to "kotlinx_serialization",
            "useCoroutines" to "true",
            "dateLibrary" to "string",
            "omitGradleWrapper" to "true",
            "sourceFolder" to "src/main/kotlin",
        ),
    )
}

android {
    namespace = "com.quorum.common.network"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        minSdk = 26

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    sourceSets {
        getByName("main") {
            kotlin.directories.add(
                openApiOutputDir
                    .get()
                    .dir("src/main/kotlin")
                    .asFile
                    .path,
            )
        }
    }
}

tasks.named("preBuild").configure {
    dependsOn("openApiGenerate")
}

tasks
    .matching {
        it.name.startsWith("runKtlintCheckOverMain") || it.name.startsWith("runKtlintFormatOverMain")
    }.configureEach {
        dependsOn("openApiGenerate")
    }

dependencies {
    implementation(project(":core:common"))

    implementation(libs.androidx.core.ktx)
    api(libs.retrofit)
    implementation(libs.retrofit.converter.kotlinx.serialization)
    implementation(libs.retrofit.converter.scalars)
    api(libs.okhtttp.loggin.interceptor)
    api(libs.kotlinx.serialization.json)

    testImplementation(libs.junit)
    testImplementation(libs.okhttp.mockwebserver)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
}
